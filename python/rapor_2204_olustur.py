"""TÜBİTAK 2204-A proje raporunu resmi "Proje Yazım Şablonu" üzerine üretir.

Kullanım:  python rapor_2204_olustur.py
Çıktı   :  <proje kökü>/Kamerasiz_Goz_2204A_Proje_Raporu.docx (PDF: Word ile "Farklı Kaydet > PDF", dosya adı en çok 25 karakter, ör. proje_raporu.pdf)

- Şablon: rapor/sablon/proje_yazma_sablonu_2026-2027.docx (yarışma web sayfasındaki 2026-2027 şablonu).
  Şablonun kırmızı bilgi metinleri silinir, başlık sırası ve tablo yapısı korunur.
- Biçim (şablon + 2027 Proje Rehberi): Times New Roman 12 pt, tek satır aralığı, iki yana yaslı,
  her yandan 2,5 cm boşluk; özet 150-250 kelime; rapor en az 2, en fazla 20 sayfa; proje adı <= 15 kelime.
- Sayılar rapor/veri_raporu_sayilar.json ve rapor/VERI_RAPORU.md'den (gerçek ESP32 kayıtları) gelir.
"""
import json
import math
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

import config

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAPOR = os.path.join(KOK, "rapor")
SEKIL = os.path.join(RAPOR, "sekiller")
SONUC = config.SONUC_KLASORU
SABLON = os.path.join(RAPOR, "sablon", "proje_yazma_sablonu_2026-2027.docx")
CIKTI = os.path.join(KOK, "Kamerasiz_Goz_2204A_Proje_Raporu.docx")

# Yapay zekâ beyanı (2026-2027 şablonunun zorunlu bölümü). Bu beyan proje ekibine aittir:
# ekip, araçları ve oranları KENDİ kullanımına göre gözden geçirip gerekirse düzeltmelidir.
YZ_ARACLAR = ("Claude (Anthropic, Opus modeli, Kasım–Aralık 2026); Gemini (Google, Flash/Pro, Kasım–Aralık 2026).")
YZ_AMAC = ("Yazılım geliştirme (ESP32 kart yazılımı ve Python veri işleme, eğitim ve arayüz kodlarının yazımı, "
           "hata ayıklama ve test yazımı), veri raporu betiğinin hazırlanması, İngilizce kaynakların özetlenmesi ve "
           "proje raporu metninin taslak hâlinde yazılması ile dil düzenlemesi.")
YZ_KAPSAM = ("Yöntem bölümünde anlatılan yazılımların önemli bir kısmı ÜYZ desteğiyle yazılmış ve düzeltilmiştir. Giriş "
             "bölümündeki kaynak taraması ile raporun tüm bölümlerinin metin taslağında ÜYZ’den yararlanılmıştır. Deney "
             "düzeneğinin kurulması, kartların yerleşimi ve ölçümleri, 60 denemenin kaydedilmesi, modellerin eğitilip "
             "çalıştırılması ve sonuçların yorumlanması proje ekibi tarafından yapılmıştır.")
YZ_INSAN = ("ÜYZ’nin önerdiği kodlar gerçek ESP32 kartlar üzerinde denenmiş; geçersiz alt taşıyıcılar, kazanç (AGC) "
            "sıçramaları ve kart yerleşimi gibi sorunlar ekip ölçümleriyle bulunup düzeltilmiştir. Rapordaki bütün sayılar "
            "ekibin kendi kayıtlarından betiklerle yeniden hesaplanmış, kaynakların tamamı yayımlandıkları yerden bağımsız "
            "olarak doğrulanmış, doğrulanamayan kaynaklar çıkarılmıştır. Metin taslakları ekip tarafından okunup düzenlenmiştir.")

PROJE_ADI = "Kamerasız Göz: Çift Alıcılı Wi-Fi Kanal Durum Bilgisiyle Mahremiyet Dostu Düşme Tespiti"

with open(os.path.join(RAPOR, "veri_raporu_sayilar.json"), encoding="utf-8") as f:
    SAY = json.load(f)


def yuzde(x, n=1):
    return f"%{x * 100:.{n}f}".replace(".", ",")


def ondalik(x, n=3):
    return f"{x:.{n}f}".replace(".", ",")


def ort_ss(c, alan, yuzdelik=True, n=1):
    o, s = c[alan]
    if yuzdelik:
        return f"%{o * 100:.{n}f} ± {s * 100:.{n}f}".replace(".", ",")
    return f"{o:.3f} ± {s:.3f}".replace(".", ",")


_kars = SAY["karsilastirma"]
ESKI = next(v for k, v in _kars.items() if k.startswith("Önceki"))
YENI = next(v for k, v in _kars.items() if k.startswith("Yeni"))
OZ = SAY["ozet"]

# =====================================================================
# ŞEKİLLER (gerçek kurulum ölçülerinden çizilir)
# =====================================================================


def sekil_kurulum(yol):
    fig, ax = plt.subplots(figsize=(6.4, 5.0), dpi=200)
    gx, gy, _ = config.ODA_BOYUT
    ax.add_patch(plt.Rectangle((0, 0), gx, gy, fill=False, lw=1.6, color="#333333"))
    tx = config.VERICI_KONUM[:2]
    r1 = config.ALICI_KONUM[:2]
    r2 = config.ALICI2_KONUM[:2]
    for (a, b, renk, ad) in [(tx, r1, "#1f77b4", "Hat 1"), (tx, r2, "#d62728", "Hat 2")]:
        ax.plot([a[0], b[0]], [a[1], b[1]], color=renk, lw=2.2, label=ad)
        d = math.dist(a, b)
        # birinci Fresnel bölgesi (2,437 GHz, kanal 6) yarı genişliği
        lam = 3e8 / 2.437e9
        r = 0.5 * math.sqrt(lam * d)
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        aci = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0]))
        from matplotlib.patches import Ellipse
        ax.add_patch(Ellipse((mx, my), d + 2 * 0.02, 2 * r, angle=aci, color=renk, alpha=0.15))
        ax.text(mx, my + 0.12, f"{d:.2f} m", color=renk, ha="center", fontsize=9)
    ax.plot([r1[0], r2[0]], [r1[1], r2[1]], ls="--", color="#777777", lw=1)
    ax.text(r1[0] + 0.08, (r1[1] + r2[1]) / 2, f"{math.dist(r1, r2):.2f} m", color="#555555", fontsize=9)
    for p, ad, renk in [(tx, "TX (verici)", "#2ca02c"), (r1, "RX1 (aktif alıcı)", "#1f77b4"),
                        (r2, "RX2 (pasif dinleyici)", "#d62728")]:
        ax.scatter(*p, s=140, color=renk, zorder=5, edgecolor="black")
        ax.annotate(ad, p, xytext=(-10, 12), textcoords="offset points", ha="right", fontsize=9, weight="bold")
    ax.set_xlim(-0.1, gx + 0.1)
    ax.set_ylim(-0.1, gy + 0.1)
    ax.set_aspect("equal")
    ax.set_xlabel("x (m)")
    ax.set_ylabel("y (m)")
    ax.set_title(f"Oda üst görünüşü ({gx:.1f} m × {gy:.1f} m), kartlar yerden 0,9 m yükseklikte".replace(".", ","), fontsize=10)
    ax.legend(loc="lower left", fontsize=8)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(yol)
    plt.close(fig)


def sekil_akis(yol):
    fig, ax = plt.subplots(figsize=(9.0, 3.6), dpi=200)
    ax.axis("off")
    kutular = [
        (0.02, 0.55, "ESP32 TX\n100 Hz 802.11n\npaket yayını", "#d9ead3"),
        (0.02, 0.08, "ESP32 RX1 + RX2\n51 alt taşıyıcı genliği\n+ kart üstü süzgeçler", "#d9ead3"),
        (0.27, 0.32, "Ön işleme\nkayıp doldurma, AGC\ndüzeltmesi, 10 Hz filtre", "#cfe2f3"),
        (0.50, 0.55, "Random Forest\n54 çift hat özniteliği", "#fff2cc"),
        (0.50, 0.08, "1D-CNN\n102 kanal × 150 örnek", "#fff2cc"),
        (0.74, 0.32, "Karar motoru\nöğrenilen düşme eşiği,\nortam izi kilidi,\nhareketsizlik sayacı", "#f4cccc"),
    ]
    G, Y = 0.21, 0.36
    for x, y, metin, renk in kutular:
        ax.add_patch(FancyBboxPatch((x, y), G, Y, boxstyle="round,pad=0.01", fc=renk, ec="#444444"))
        ax.text(x + G / 2, y + Y / 2, metin, ha="center", va="center", fontsize=8.5)
    ok = dict(arrowstyle="->", lw=1.3, color="#333333")
    ax.annotate("", (0.125, 0.45), (0.125, 0.55), arrowprops=ok)
    ax.annotate("", (0.27, 0.50), (0.23, 0.30), arrowprops=ok)
    ax.annotate("", (0.50, 0.72), (0.48, 0.55), arrowprops=ok)
    ax.annotate("", (0.50, 0.26), (0.48, 0.45), arrowprops=ok)
    ax.annotate("", (0.74, 0.55), (0.71, 0.72), arrowprops=ok)
    ax.annotate("", (0.74, 0.45), (0.71, 0.26), arrowprops=ok)
    ax.annotate("", (0.845, 0.12), (0.845, 0.32), arrowprops=ok)
    ax.text(0.845, 0.06, "yerel arayüz ve acil durum bildirimi", ha="center", va="center", fontsize=8.5)
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    fig.tight_layout()
    fig.savefig(yol)
    plt.close(fig)


def sekil_durum(yol):
    """Canlı karar motorunun durum makinesi (motor.py _karar ile birebir)."""
    from matplotlib.patches import FancyBboxPatch
    fig, ax = plt.subplots(figsize=(9.6, 5.6), dpi=200)
    ax.axis("off")
    G, Y = 0.19, 0.13
    K = {
        "hsz": (0.42, 1.12, "UZUN HAREKETSİZLİK\n(30 dk; 23–07 arası hariç)", "#ece3f7"),
        "bos": (0.10, 0.78, "BOŞ ODA", "#e8f4e8"),
        "var": (0.42, 0.78, "BİRİ VAR\n(sakin)", "#e3eefb"),
        "hareket": (0.78, 0.78, "HAREKET /\nGÜÇLÜ HAREKET", "#fff4d6"),
        "acil": (0.10, 0.36, "KİŞİ KALKAMADI\n(acil bildirim)", "#f2a7a7"),
        "dusme": (0.42, 0.36, "DÜŞME\nALGILANDI", "#f8cfcf"),
        "aday": (0.78, 0.36, "DÜŞME ADAYI\n(an t_d)", "#fde2cf"),
        "cikis": (0.78, -0.02, "ODADAN ÇIKTI\n(alarm iptal)", "#eeeeee"),
    }
    for x, y, t, c in K.values():
        ax.add_patch(FancyBboxPatch((x - G / 2, y - Y / 2), G, Y, boxstyle="round,pad=0.012",
                                    fc=c, ec="#333333", lw=1.1))
        ax.text(x, y, t, ha="center", va="center", fontsize=8.5, weight="bold")

    def ok(a, b, metin, tx, ty, rad=0.0, ha="center"):
        (x1, y1), (x2, y2) = K[a][:2], K[b][:2]
        yatay = abs(y1 - y2) < 0.01
        sh = 50 if yatay else 26
        ax.annotate("", (x2, y2), (x1, y1),
                    arrowprops=dict(arrowstyle="-|>", lw=1.2, color="#444444", shrinkA=sh, shrinkB=sh,
                                    connectionstyle=f"arc3,rad={rad}"))
        ax.text(tx, ty, metin, ha=ha, va="center", fontsize=7.6, color="#111111",
                bbox=dict(fc="white", ec="#bbbbbb", lw=0.5, pad=1.5))

    ok("bos", "var", "v > 1,00", 0.26, 0.885, rad=-0.35)
    ok("var", "bos", "v < 0,75 (+4 s)", 0.26, 0.675, rad=-0.35)
    ok("var", "hareket", "s > 1,0", 0.60, 0.885, rad=-0.35)
    ok("hareket", "var", "s < 0,7", 0.60, 0.675, rad=-0.35)
    ok("var", "hsz", "t − max(t_h, t_m) > 1800 s", 0.44, 0.96, ha="left")
    ok("hareket", "aday", "D(t) = 1  ve\n(p ≥ 0,80 veya m ≥ 0,85)", 0.83, 0.57, ha="left")
    ok("aday", "dusme", "g < 12 s veya h > 2 s", 0.60, 0.40)
    ok("dusme", "acil", "h > 15 s", 0.26, 0.40)
    ok("aday", "cikis", "g > 2,5 s,  p < 0,65,  m < 0,65", 0.83, 0.17, ha="left")
    ok("dusme", "var", "s_ham > 2,0 (kalktı)", 0.40, 0.57, ha="right")
    ax.set_xlim(-0.02, 1.12)
    ax.set_ylim(-0.12, 1.22)
    fig.tight_layout()
    fig.savefig(yol)
    plt.close(fig)

os.makedirs(SEKIL, exist_ok=True)
S_KURULUM = os.path.join(SEKIL, "rapor_kurulum_ust_gorunus.png")
S_AKIS = os.path.join(SEKIL, "rapor_sistem_akisi.png")
sekil_kurulum(S_KURULUM)
sekil_akis(S_AKIS)
S_DURUM = os.path.join(SEKIL, "rapor_durum_makinesi.png")
sekil_durum(S_DURUM)

# =====================================================================
# BELGE: resmi şablonu aç, bilgi metinlerini sil, sayfa düzenini ayarla
# =====================================================================
doc = Document(SABLON)
govde = doc.element.body
for el in list(govde):
    if el.tag != qn("w:sectPr"):
        govde.remove(el)

for sec in doc.sections:
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Cm(2.5)

# Sayfa numarası şablonun alt bilgisinde zaten var.
normal = doc.styles["Normal"]
normal.font.name = "Times New Roman"
normal.font.size = Pt(12)
_rpr = normal.element.get_or_add_rPr()
_rf = _rpr.find(qn("w:rFonts"))
if _rf is None:
    _rf = OxmlElement("w:rFonts")
    _rpr.append(_rf)
for _a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
    _rf.set(qn(_a), "Times New Roman")
normal.paragraph_format.line_spacing = 1.0
normal.paragraph_format.space_before = Pt(0)
normal.paragraph_format.space_after = Pt(6)
normal.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

SIYAH = RGBColor(0, 0, 0)
SEKIL_NO = [0]
TABLO_NO = [0]


def _font(run, boyut=12, kalin=False, italik=False, renk=None):
    run.font.name = "Times New Roman"
    run.font.size = Pt(boyut)
    run.bold = kalin
    run.italic = italik
    run.font.color.rgb = renk or SIYAH
    rp = run._r.get_or_add_rPr()
    rf = rp.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rp.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs"):
        rf.set(qn(a), "Times New Roman")


def _p(hiza=WD_ALIGN_PARAGRAPH.JUSTIFY, once=0, sonra=6, birlikte=False):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.alignment = hiza
    pf.space_before = Pt(once)
    pf.space_after = Pt(sonra)
    pf.line_spacing = 1.0
    pf.keep_with_next = birlikte
    return p


def baslik1(metin, yeni_sayfa=False):
    p = _p(WD_ALIGN_PARAGRAPH.LEFT, 12, 6, True)
    p.paragraph_format.page_break_before = yeni_sayfa
    _font(p.add_run(metin), 12, kalin=True)


def baslik2(metin):
    p = _p(WD_ALIGN_PARAGRAPH.LEFT, 8, 4, True)
    _font(p.add_run(metin), 12, kalin=True, italik=True)


def paragraf(metin, kalin_on=None, boyut=12):
    p = _p()
    if kalin_on:
        _font(p.add_run(kalin_on), boyut, kalin=True)
    _font(p.add_run(metin), boyut)
    return p


def madde(kalin_on, metin):
    p = _p(sonra=4)
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.first_line_indent = Cm(-0.4)
    _font(p.add_run("•  "), 12, kalin=True)
    if kalin_on:
        _font(p.add_run(kalin_on), 12, kalin=True)
    _font(p.add_run(metin), 12)


DENKLEM_NO = [0]


def denklem(metin):
    DENKLEM_NO[0] += 1
    p = _p(WD_ALIGN_PARAGRAPH.CENTER, 4, 4)
    _font(p.add_run(metin + "      "), 12, italik=True)
    _font(p.add_run(f"({DENKLEM_NO[0]})"), 12)


def _hucre(cell, metin, boyut=10, kalin=False, orta=False, dolgu=None):
    if dolgu:
        cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:fill="{dolgu}"/>'))
    cell._tc.get_or_add_tcPr().append(parse_xml(f'<w:vAlign {nsdecls("w")} w:val="center"/>'))
    cp = cell.paragraphs[0]
    cp.alignment = WD_ALIGN_PARAGRAPH.CENTER if orta else WD_ALIGN_PARAGRAPH.LEFT
    pf = cp.paragraph_format
    pf.space_before = Pt(1)
    pf.space_after = Pt(1)
    pf.line_spacing = 1.0
    _font(cp.add_run(metin), boyut, kalin=kalin)


def tablo(baslik, sutunlar, satirlar, boyut=10, vurgu=None, not_metni=None):
    """Başlık tablonun üstünde (APA). Metinde 'Tablo N' ile atıf yapılmalı."""
    TABLO_NO[0] += 1
    p = _p(WD_ALIGN_PARAGRAPH.LEFT, 6, 3, True)
    _font(p.add_run(f"Tablo {TABLO_NO[0]}. "), 11, kalin=True)
    _font(p.add_run(baslik), 11)
    t = doc.add_table(rows=1 + len(satirlar), cols=len(sutunlar))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, s in enumerate(sutunlar):
        _hucre(t.rows[0].cells[j], s, boyut, kalin=True, orta=True, dolgu="D9E2F3")
    for i, satir in enumerate(satirlar, start=1):
        kalin = vurgu is not None and vurgu(satir)
        for j, v in enumerate(satir):
            _hucre(t.rows[i].cells[j], v, boyut, kalin=kalin, orta=j > 0, dolgu="F2F5FA" if kalin else None)
    for i, satir in enumerate(t.rows):  # satırlar bölünmesin, tablo başlığı tek kalmasın
        trPr = satir._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        if i < len(t.rows) - 1:
            for c in satir.cells:
                for cp in c.paragraphs:
                    cp.paragraph_format.keep_with_next = True
    if not_metni:
        q = _p(sonra=6)
        _font(q.add_run(not_metni), 10, italik=True)
    else:
        _p(sonra=2)
    return TABLO_NO[0]


def sekil(yollar, aciklama, genislik_cm=14.0):
    """Başlık şeklin altında. Birden çok yol verilirse yan yana konur."""
    SEKIL_NO[0] += 1
    if isinstance(yollar, str):
        yollar = [yollar]
    p = _p(WD_ALIGN_PARAGRAPH.CENTER, 4, 2, True)
    w = genislik_cm / len(yollar)
    for y in yollar:
        p.add_run().add_picture(y, width=Cm(w))
    q = _p(WD_ALIGN_PARAGRAPH.CENTER, 0, 8)
    _font(q.add_run(f"Şekil {SEKIL_NO[0]}. "), 11, kalin=True)
    _font(q.add_run(aciklama), 11)
    return SEKIL_NO[0]


def sayfa_sonu():
    doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)


# =====================================================================
# KAPAK BİLGİLERİ (şablondaki üç satır)
# =====================================================================
paragraf("Yazılım", kalin_on="Proje Ana Alanı\t\t: ")
paragraf("Yapay Zekâ", kalin_on="Proje Tematik Alanı\t: ")
paragraf(PROJE_ADI, kalin_on="Proje Adı (Başlığı)\t: ")
assert len(PROJE_ADI.replace(":", "").split()) <= 15, "Proje adı 15 kelimeyi geçmemeli"

# =====================================================================
# ÖZET
# =====================================================================
p = _p(once=6, sonra=4)
_font(p.add_run("Yapay Zekâ Araçları Kullanım Beyanı:"), 12, kalin=True)
paragraf(YZ_ARACLAR, kalin_on="Kullanılan araçlar: ")
paragraf(YZ_AMAC, kalin_on="Kullanım amacı: ")
paragraf(YZ_KAPSAM, kalin_on="Kullanım kapsamı: ")
paragraf(YZ_INSAN, kalin_on="İnsan müdahalesi: ")

baslik1("Özet")
OZET = (
    "Bu projede, kamera, mikrofon veya giyilebilir sensör kullanmadan yalnızca Wi-Fi Kanal Durum Bilgisi (CSI) "
    "ölçümleriyle yalnız yaşayan yaşlı bireylerde düşmeyi ve düşme sonrası hareketsizliği tespit eden, yerel çalışan "
    "ve düşük maliyetli bir sistem geliştirilmesi amaçlanmıştır. Tek verici–alıcı hattında oluşan algılama kör "
    "açılarını azaltmak için üç ESP32 mikrodenetleyicisiyle bir verici, bir aktif alıcı ve bir pasif dinleyici "
    "alıcıdan oluşan üçgen bir düzenek kurulmuştur. Verici saniyede 100 paket göndermekte, her alıcı 51 aktif alt "
    "taşıyıcının genliğini ölçmektedir. Kart üzerinde kaynak, çerçeve tipi ve tekrar paket süzgeçleri; bilgisayarda "
    "kayıp paket doldurma, paket bazlı kazanç düzeltmesi ve 10 Hz alçak geçiren filtre uygulanmıştır. Boş oda, dört "
    f"normal hareket türü ve düşmeden oluşan {OZ['deneme']} çift alıcılı denemeden {OZ['pencere']} pencere elde "
    "edilmiş; 54 öznitelikli Random Forest ile 102 kanallı hafif bir 1D-CNN modeli deneme bazlı beş katlı çapraz "
    f"doğrulamayla karşılaştırılmıştır. Kayıtlarda ortalama paket hızı {ondalik(OZ['rx1_hz']['ort'], 1)} Hz, kayıp "
    "paket oranı %0 olmuştur. Boş oda sınıfı hatasız ayrılmıştır. Dengeli Random Forest ve çapraz doğrulamayla seçilen "
    f"düşme eşiğiyle beş tekrarın ortalamasında doğruluk {yuzde(YENI['dogruluk'][0])}, makro F1 "
    f"{yuzde(YENI['makro_f1'][0])}, düşme duyarlılığı {yuzde(YENI['duyarlilik'][0])}, yanlış alarm oranı "
    f"{yuzde(YENI['yanlis_alarm'][0])} ve düşme AUC değeri {ondalik(YENI['auc'][0])} bulunmuştur. 1D-CNN bir "
    "pencereyi bir milisaniyenin altında sınıflandırmıştır. Öğrenme eğrisinin henüz doymamış olması, düşme kaydı "
    "sayısı arttıkça başarımın yükseleceğini göstermektedir."
)
_kelime = len(re.findall(r"\S+", OZET))
assert 150 <= _kelime <= 250, f"Özet {_kelime} kelime; 150-250 olmalı"
paragraf(OZET)
paragraf("Wi-Fi CSI, düşme tespiti, ESP32, makine öğrenmesi, mahremiyet", kalin_on="Anahtar Kelimeler: ")

# =====================================================================
# AMAÇ
# =====================================================================
baslik1("Amaç")
paragraf(
    "Projenin amacı, optik kamera, mikrofon veya vücuda takılan bir sensör kullanmadan, üç düşük maliyetli ESP32 "
    "mikrodenetleyicisi arasındaki Wi-Fi Kanal Durum Bilgisi (CSI) değişimlerini çözümleyerek yalnız yaşayan yaşlı "
    "bireylerde düşmeyi ve düşme sonrası hareketsizliği tespit eden, tamamen yerel çalışan ve mahremiyeti koruyan bir "
    "yapay zekâ sistemi geliştirmek ve bu sistemin başarımını gerçek kayıtlarla, veri sızıntısı olmayan bir doğrulama "
    "düzeniyle ölçmektir."
)
paragraf(
    "Düşmelerin en sık yaşandığı banyo ve yatak odasında kamera kullanılamamakta, bileklik ve saat gibi giyilebilir "
    "cihazlar ise unutulma ve şarj sorunları nedeniyle sürekli izleme sağlayamamaktadır. Wi-Fi tabanlı temassız algılama "
    "bu soruna aday bir çözümdür; ancak gerçek bir evde güvenle kullanılmasını engelleyen dört eksiklik vardır. Proje bu "
    "eksikliklere aşağıdaki somut hedeflerle çözüm getirmeyi amaçlamaktadır:"
)
madde("Maliyet ve kör açı: ",
      "Öncü sistemlerin çoğu üretimi durmuş pahalı ağ kartlarına, ESP32 kullanan güncel çalışmalar ise tek bir "
      "verici–alıcı hattına dayanmaktadır. Hatta paralel gerçekleşen düşmelerde sinyal yolu az değiştiği için kör açılar "
      "oluşur. Hedef, ağ trafiğini bozmayan pasif dinleyici ikinci bir alıcı ekleyerek iki hatlı (102 kanallı) bir "
      "düzenek kurmak ve her pencerede hareketi daha güçlü gören hattı öne alan bir füzyonla yön bağımlılığını azaltmaktır.")
madde("Odadan çıkış ile hareketsizliğin karışması: ",
      "Yalnızca anlık hareket enerjisine bakan sistemler, kişinin hızla odadan çıkmasını yere düşüp hareketsiz kalmasıyla "
      "karıştırır. Hedef, boş oda referansından statik sapmayı ölçen bir “ortam izi” kilidiyle bu iki durumu ayırmaktır.")
madde("Donanım gürültüsü ve güvenilir doğrulama: ",
      "ESP32 kartlarında paketten pakete değişen kazanç (AGC), geçersiz ilk baytlar ve komşu ağ paketleri CSI kalitesini "
      "düşürür. Hedef, kart üzerinde ve bilgisayarda temiz bir ön işleme hattı kurmak; modelleri aynı denemenin "
      "pencerelerini asla eğitim ve teste birlikte koymayan deneme bazlı çapraz doğrulamayla dürüstçe ölçmektir.")
madde("Hafif ve gerçek zamanlı yapay zekâ: ",
      "Hedef, sıradan bir bilgisayarda bile gerçek zamanlı çalışan hafif modeller (Random Forest ve 1D-CNN) "
      "geliştirmek, bunları karşılaştırmak ve hangi verinin başarımı en çok artıracağını öğrenme eğrisiyle belirlemektir.")

paragraf("Projenin başarısı Tablo 1’deki ölçülebilir hedeflerle değerlendirilmiştir. Hedeflere ulaşılma durumu Sonuç ve "
         "Tartışma bölümünde (Tablo 16) verilmiştir.")
tablo(
    "Projenin ölçülebilir hedefleri",
    ["Hedef", "Ölçüt", "Hedef değer"],
    [
        ["H1. Güvenilir kayıt", "Paket hızı ve kayıp paket oranı", "≥ 90 Hz, kayıp ≤ %2"],
        ["H2. Varlık tespiti", "Boş oda sınıfının doğru ayrılma oranı", "≥ %95"],
        ["H3. Düşme ayrımı", "Düşme AUC değeri (yanlış alarm ≤ %10 iken)", "≥ 0,75"],
        ["H4. Düşme yakalama", "Düşme duyarlılığı (yanlış alarm ≤ %10 iken)", "≥ %80"],
        ["H5. Gerçek zamanlılık", "Pencere başına çıkarım süresi", "< 500 ms (karar adımı)"],
        ["H6. Düşük maliyet", "Toplam donanım maliyeti", "< 1000 TL"],
    ],
)

# =====================================================================
# GİRİŞ
# =====================================================================
baslik1("Giriş")
paragraf(
    "Dünya Sağlık Örgütü verilerine göre düşmeler, istem dışı yaralanma ölümlerinin dünya genelindeki ikinci büyük "
    "nedenidir; her yıl yaklaşık 684.000 kişi düşme sonucu yaşamını yitirmekte ve en yüksek ölüm oranı 60 yaş üstünde "
    "görülmektedir (World Health Organization [WHO], 2021). Yalnız yaşayan bir yaşlının düştükten sonra uzun süre yerde "
    "kalması müdahaleyi geciktirerek riski artırmaktadır. Bu nedenle düşmenin, kişinin mahremiyetine dokunmadan ve "
    "kişiden bir şey takmasını beklemeden algılanması önemli bir ihtiyaçtır. Türkiye’de 65 yaş ve üzeri nüfus 2024 "
    "yılında 9.112.298 kişiye ulaşmış, toplam nüfus içindeki payı 2019’daki %9,1’den %10,6’ya yükselmiştir (Türkiye "
    "İstatistik Kurumu [TÜİK], 2025). Nüfus yaşlandıkça evde bağımsız yaşayan yaşlıların güvenliğini düşük maliyetle "
    "sağlayan çözümlere duyulan ihtiyaç da artmaktadır."
)
paragraf(
    "Wi-Fi sinyallerinin yalnızca iletişim için değil, ortamdaki insan hareketini temassız algılamak için de "
    "kullanılabileceği gösterilmiştir (Ma vd., 2019). OFDM tabanlı Wi-Fi’de alıcının ölçtüğü Kanal Durum Bilgisi, "
    "sinyalin duvar, mobilya ve insan vücudundan yansıyarak oluşturduğu çok yollu yayılımı her alt taşıyıcı frekansında "
    "(fₖ) ayrı ayrı yakalar. Zamanla değişen kanal yanıtı Denklem 1 ile ifade edilir (Ma vd., 2019):"
)
denklem("H(fₖ, t) = H_statik(fₖ) + Σₗ aₗ(t) · exp(−j2π fₖ dₗ(t) / c)")
paragraf(
    "Burada H_statik sabit nesnelerden gelen yansımaları, l insandan yansıyan dinamik yolları, aₗ(t) yansıma genliğini, "
    "dₗ(t) yol uzunluğunu ve c ışık hızını gösterir. Yürüme, oturma veya düşme gibi hareketler aₗ(t) ve dₗ(t) "
    "değerlerini farklı biçimlerde değiştirdiğinden her etkinlik CSI genliğinde kendine özgü bir zaman ve frekans izi bırakır."
)
paragraf(
    "Bu alandaki öncü çalışmalardan WiFall (Wang, Wu ve Ni, 2017) ve RT-Fall (Wang vd., 2017) ticari Wi-Fi kartlarıyla "
    "temassız düşme tespitinin mümkün olduğunu göstermiş; Anti-Fall (Zhang vd., 2015) iki anten arasındaki faz farkını "
    "kullanarak düşmeyi düşmeye benzeyen hareketlerden ayırmış ve WiFall’a göre yanlış alarmı azaltmıştır. CARM "
    "(Wang vd., 2015) CSI değişimini insan hareket hızıyla ilişkilendiren bir model önermiş, FallDeFi (Palipana vd., 2018) "
    "ortam değişimine dayanıklı zaman-frekans özniteliklerinin önemini ortaya koymuştur. Yousefi vd. (2017) klasik makine "
    "öğrenmesi ile derin öğrenmenin CSI tabanlı etkinlik tanımadaki güçlü ve zayıf yönlerini karşılaştırmıştır. Chu vd. "
    "(2023) dört farklı ortamda toplanan 700’den fazla örnekle derin öğrenme tabanlı düşme tespitinde %96’nın üzerinde "
    "doğruluk bildirmiştir."
)
paragraf(
    "Wi-Fi algılama günümüzde standartlaşma aşamasındadır: IEEE 802.11bf çalışması yeni nesil cihazların algılamayı "
    "doğrudan desteklemesini hedeflemektedir (Chen, Song vd., 2023). SenseFi (Yang vd., 2023) farklı derin öğrenme "
    "modellerini ortak veri setlerinde karşılaştırmış; Chen, Zhou ve Lin (2023) ise modellerin yeni odalara ve yeni "
    "kişilere genellenmesini alanın en önemli açık sorunu olarak göstermiştir. Donanım tarafında pahalı ağ kartları yerine "
    "ESP32 gibi düşük maliyetli mikrodenetleyicilerle uçta algılama yapan çalışmalar öne çıkmıştır (Hernandez ve Bulut, "
    "2020, 2023; Strohmayer ve Kampel, 2023). En yakın güncel çalışmada Amritha vd. (2026) tek verici ve tek alıcı ESP32 "
    "ile 29 örnek üzerinde %93,1 doğruluk bildirmiş, ancak veri setinin küçük olduğunu ve yürüme örneklerinin düşük yanlış "
    "alarm oranını kanıtlamaya yetmediğini belirtmiştir."
)
paragraf(
    "Tablo 2’de görüldüğü gibi incelenen çalışmalarda (i) ikinci bir ESP32 alıcının ağ trafiğini bozmadan pasif "
    "dinleyici olarak kullanılıp iki hatlı yönden bağımsız düşme tespitine uygulanması, (ii) düşmeye benzeyen günlük "
    "hareketlerin (oturma, yatma, eğilme, ani durma) “zor negatif” olarak veri setine bilinçli biçimde konulması, "
    "(iii) odadan çıkış ile düşme sonrası hareketsizliğin statik profil kilidiyle ayrılması ve (iv) aynı denemenin "
    "pencerelerini eğitim ve teste karıştırmayan doğrulamayla düşme eşiğinin veriden öğrenilmesi birlikte ele "
    "alınmamıştır. Bu proje bu boşluğu doldurmayı hedeflemektedir."
)
tablo(
    "Literatürdeki çalışmalar ile önerilen sistemin karşılaştırılması",
    ["Çalışma", "Donanım", "Yöntem", "Zor negatif", "Çıkış–düşme ayrımı", "Maliyet"],
    [
        ["WiFall / RT-Fall (2017)", "Ticari ağ kartı + PC", "SVM / RF", "Kısmen", "Yok", "Yüksek"],
        ["Anti-Fall (Zhang vd., 2015)", "Çift antenli ağ kartı", "Faz farkı + SVM", "Var", "Yok", "Yüksek"],
        ["FallDeFi (Palipana vd., 2018)", "Ticari ağ kartı + PC", "Zaman-frekans + RF", "Var", "Yok", "Yüksek"],
        ["Chu vd. (2023)", "CSI toplama araçları", "Derin öğrenme (görüntü)", "Var", "Yok", "Orta"],
        ["Amritha vd. (2026)", "1 TX + 1 RX ESP32", "Dalgacık + LogitBoost", "Yok (yalnız yürüme)", "Yok", "Düşük"],
        ["Bu proje", "1 TX + 2 RX ESP32 (pasif dinleyici)", "RF (54 öz.) + 1D-CNN + öğrenilen eşik",
         "Var (4 tür)", "Var (ortam izi)", "Çok düşük"],
    ],
    boyut=9,
    vurgu=lambda s: s[0] == "Bu proje",
)
paragraf(
    "Kamera ve giyilebilir sensör kullanmadan, iki alıcılı düşük maliyetli bir ESP32 düzeneğinden "
    "alınan CSI genlikleriyle düşme, boş oda ve düşmeye benzeyen günlük hareketlerden güvenilir biçimde ayrılabilir mi? "
    "Hipotez: İkinci (pasif) alıcının eklenmesi ve temiz bir ön işleme hattı, boş odanın neredeyse hatasız ayrılmasını ve "
    "düşmenin, yanlış alarm oranı %10’un altında tutulurken şans düzeyinin belirgin biçimde üzerinde (AUC > 0,75) "
    "ayırt edilmesini sağlar. Hipotez, deneme bazlı çapraz doğrulama ile sınanmıştır.",
    kalin_on="Araştırma sorusu ve hipotez: ",
)

# =====================================================================
# YÖNTEM
# =====================================================================
baslik1("Yöntem")
paragraf(
    "Çalışmada nicel deneysel araştırma deseni ile mühendislik tasarım süreci (ihtiyaç analizi, prototip, test, "
    "iyileştirme) birlikte kullanılmıştır. Sistem; üç ESP32’li algılama düzeneği, kart üzerinde ve bilgisayarda çalışan "
    "sinyal ön işleme hattı, kontrollü veri toplama protokolü, iki yapay zekâ modeli, canlı karar motoru ve veri "
    "sızıntısız doğrulama adımlarından oluşmaktadır. Uçtan uca veri akışı Şekil 1’de verilmiştir."
)
sekil(S_AKIS, "Sistemin uçtan uca veri akışı.", 15.0)

baslik2("Deney düzeneği")
paragraf(
    f"Ölçümler {ondalik(config.ODA_BOYUT[0], 1)} m × {ondalik(config.ODA_BOYUT[1], 1)} m boyutlu bir oda içinde yapılmıştır. Kartlar, "
    "insan gövdesinin ortasına denk gelecek şekilde yerden 0,9 m yükseklikte, antenleri metal yüzeylerden uzak ve "
    "birbirine paralel olacak biçimde üçgen düzende yerleştirilmiştir. Verici–RX1 ve verici–RX2 uzaklıkları 1,5 m, "
    "RX1–RX2 uzaklığı 1,0 m’dir (Şekil 2). Düşme denemeleri kalın bir jimnastik minderi üzerinde yapılmıştır. Kullanılan donanım ve maliyeti Tablo 3’te verilmiştir."
)
sekil(S_KURULUM, "Deney odasında üç ESP32 kartının yerleşimi ve her hattın birinci Fresnel bölgesi (2,437 GHz).", 11.0)
madde("Verici (TX): ",
      "Kanal 6’da (2,437 GHz) yalnızca bu düzenek için ayrılmış bir erişim noktası kurar. 20 MHz bant genişliği, sabit "
      "802.11n MCS0 modülasyonu ve kapalı güç tasarrufu ile mikro saniye zamanlayıcısına bağlı olarak saniyede 100 UDP "
      "paketi gönderir. Sabit modülasyon, CSI ölçümünün paketten pakete aynı koşulda yapılmasını sağlar.")
madde("Birinci alıcı (RX1): ",
      "Vericiye istemci olarak bağlanır ve her paketin 64 alt taşıyıcılı LLTF alanından CSI genliği hesaplar. Seri port "
      "aktarımı Wi-Fi kesmesinden ayrı bir kuyruk üzerinden 921600 baud hızında yapılır; böylece aktarım sırasında paket "
      "kaybedilmez.")
madde("İkinci alıcı (RX2): ",
      "Vericinin bağlantısını ve zamanlamasını bozmamak için pasif dinleyici (promiscuous) modda çalışır, aynı paketleri "
      "ikinci bir açıdan dinleyerek ikinci bir CSI akışı üretir. Ölçümler USB ile ya da kablosuz olarak RX1 üzerinden aktarılabilir.")
tablo(
    "Deney düzeneğinde kullanılan donanım ve yaklaşık maliyet",
    ["Bileşen", "Adet", "Görevi", "Yaklaşık maliyet"],
    [
        ["ESP32-WROOM-32 geliştirme kartı", "3", "1 verici, 1 aktif alıcı, 1 pasif dinleyici", "~660 TL"],
        ["USB kablo ve taşınabilir güç kaynağı", "3", "Besleme ve 921600 baud veri aktarımı", "~150 TL"],
        ["Sabitleme standı", "3", "Kartları 0,9 m yükseklikte sabit tutma", "~100 TL"],
        ["Bilgisayar", "1", "Sinyal işleme, model eğitimi, canlı arayüz", "Mevcut"],
        ["Toplam", "—", "Kamera ve giyilebilir sensör gerektirmeyen tam sistem", "~910 TL"],
    ],
    vurgu=lambda s: s[0] == "Toplam",
)

baslik2("Kart üzerinde süzgeçleme")
paragraf(
    "Alıcı kartlar her CSI ölçümünü bilgisayara göndermeden önce Tablo 4’teki süzgeçlerden geçirir. Her süzgecin attığı "
    "paket sayısı beş saniyede bir durum satırıyla raporlanır; böylece kayıt sırasında veri kalitesi izlenebilir. Ayrıca "
    "üç kartta da, döngü beş saniye takılırsa kartı yeniden başlatan bir bekçi (watchdog) zamanlayıcısı vardır."
)
tablo(
    "Alıcı kartlarda uygulanan süzgeçler",
    ["Süzgeç", "Atılan paket", "Amacı"],
    [
        ["Kaynak adresi", "Vericiden gelmeyen tüm paketler", "Komşu modem ve telefon paketlerini ayıklamak"],
        ["Çerçeve tipi", "802.11n olmayan çerçeveler", "Farklı modülasyonla ölçülen CSI’yi dışlamak"],
        ["Hata", "Hatalı işaretli, kısa veya tamamen sıfır CSI", "Bozuk ölçümleri ayıklamak"],
        ["Tekrar", "802.11 yeniden iletim kopyaları", "Aynı paketin iki kez sayılmasını önlemek"],
        ["Kayıp tespiti", "Atılmaz; sıra numarası atlanır", "Bilgisayarın boşluğu ara değerle doldurması"],
    ],
)

baslik2("Sinyal ön işleme")
paragraf(
    "ESP32’nin CSI tamponunda her alt taşıyıcı için birer bayt gerçek (I) ve sanal (Q) bileşen bulunur. Gerçek kart "
    "ölçümlerinde 0 ve 1 numaralı alt taşıyıcıların hiç değişmediği (standart sapma 0) ve 27–37 aralığındaki koruma "
    "bantlarının sıfır olduğu görülmüştür. Bu nedenle her alıcıdan yalnızca 51 aktif alt taşıyıcı (2–26 ve 38–63) "
    "kullanılmış, iki alıcıdan toplam 102 kanal elde edilmiştir. Taşıyıcı frekans kaymasından kaynaklanan faz gürültüsünden "
    "kaçınmak için genlik kullanılmıştır (Denklem 2)."
)
denklem("Aₖ(t) = √( Iₖ(t)² + Qₖ(t)² )")
paragraf(
    "Sıra numarasındaki boşluklar doğrusal ara değerle doldurulmuştur. ESP32’nin otomatik kazanç denetimi (AGC) paketten "
    "pakete ani genlik sıçramalarına yol açtığından her paket kendi 51 taşıyıcı ortalamasına bölünerek ölçeklenmiştir "
    "(Denklem 3). Ardından insan hareketinin bulunduğu bandın dışında kalan gürültü, 4. dereceden, 10 Hz kesim "
    "frekanslı, faz kaydırmayan (ileri-geri uygulanan) Butterworth alçak geçiren filtreyle bastırılmıştır."
)
denklem("X̃(t, k) = Aₖ(t) / [ (1/51) · Σⱼ Aⱼ(t) ]")

baslik2("Veri toplama protokolü ve çalışma grubu")
paragraf(
    "Veriler, proje kapsamında geliştirilen rehberli kayıt aracıyla toplanmıştır. Araç her denemede sesli “başla” "
    "uyarısı verir, 6,0 saniye (alıcı başına yaklaşık 600 paket) boyunca iki alıcıyı eş zamanlı kaydeder ve dosyayı "
    "sınıf__kişi__oda__tekrar biçiminde adlandırır. Her alt sınıftan 10 deneme olmak üzere toplam 60 deneme kaydedilmiştir. "
    "Sınıflar ve uygulama biçimi Tablo 5’te verilmiştir. Günlük hayatta düşmeyle karışabilecek hareketler, modelin "
    "yanlış alarm üretip üretmediğini sınamak için “zor negatif” olarak bilinçli biçimde veri setine konulmuştur."
)
tablo(
    "Veri setindeki sınıflar ve deney protokolü",
    ["Eğitim sınıfı", "Alt sınıf (deneme)", "Uygulama"],
    [
        ["Boş oda", "bos (10)", "Odada kimse bulunmadan kayıt"],
        ["Normal hareket", "yürüme (10), oturma (10), yatma (10), diğer (10)",
         "Üçgen içinde yürüme, sandalyeye oturma, mindere yavaşça uzanma; eğilip nesne alma, ani durma"],
        ["Düşme", "düşme (10)", "Ayaktan mindere öne, yana veya geriye düşüp ardından hareketsiz kalma"],
    ],
)
paragraf(
    "Kayıtların tamamı, danışman öğretmen gözetiminde, sağlıklı bir proje ekibi üyesi (anonim kod: kisi1) "
    "tarafından tek odada alınmıştır. Dışarıdan hasta veya yaşlı katılımcı kullanılmamış; anket, kamera veya ses kaydı "
    "alınmamıştır. Katılımcıdan (18 yaş altı için velisinden) yazılı aydınlatılmış onam alınmış, dosyalarda gerçek "
    "ad yerine anonim kod kullanılmıştır. Kartlar 2,4 GHz bandının yasal sınırları (20 dBm’nin altında) içinde, sıradan "
    "bir ev modemiyle aynı güç düzeyinde çalışmaktadır.",
    kalin_on="Çalışma grubu ve etik: ",
)

baslik2("Kalite denetimi")
paragraf(
    "Eğitimden önce her deneme otomatik olarak denetlenmiştir. Ölçütler: RX1 paket hızı en az 80 Hz, kayıp paket en "
    "fazla %10, sıra numarası geriye gitmemeli, en fazla 3 ölü alt taşıyıcı ve RX2 hızı en az 25 Hz. Ayrıca her alt "
    "sınıfta hareket enerjisi sağlam z-skoruyla taranarak etiketi şüpheli denemeler (|z| > 3,5) işaretlenmiş, birebir "
    "kopya dosyalar SHA-256 özetiyle aranmıştır. Önceden tek alıcıyla ve farklı bir kart yerleşimiyle alınmış 18 eski "
    "kayıt, alt taşıyıcı profili yeni kayıtlardan belirgin biçimde farklı olduğu için ayrı bir deneyle incelenmiştir."
)

baslik2("Pencereleme ve çift hat özniteliği")
paragraf(
    "Her denemeden 3,0 saniyelik pencereler çıkarılmıştır. Olay sınıflarında pencere, hareket enerjisinin tepe noktası "
    "çevresine beş farklı kaydırmayla (−0,6 ile +0,6 s) yerleştirilmiş, böylece 60 denemeden 277 değerlendirme penceresi "
    "elde edilmiştir. Eğitimde aynı gerçek kayıtlardan 13 kaydırmayla daha fazla pencere üretilmiş (465 eğitim penceresi), "
    "test ise her zaman standart pencerelerle yapılmıştır. Her pencerede iki alıcının hareket enerjisi karşılaştırılmış; "
    "hareketi daha güçlü gören alıcı “baskın hat”, diğeri “yardımcı hat” olarak sıralanmıştır. Böylece bir hatta paralel "
    "gerçekleşen düşme diğer hat tarafından öne çıkarılır. Random Forest için çıkarılan öznitelikler Tablo 6’da verilmiştir."
)
tablo(
    "Random Forest modeli için çıkarılan 54 çift hat özniteliği",
    ["Grup", "Adet", "İçerik"],
    [
        ["Baskın hat: istatistik ve PCA", "9", "Alt taşıyıcı std (ort., maks., medyan), 1. temel bileşen std, aralık, "
         "maks. fark, çarpıklık, basıklık, açıklanan varyans"],
        ["Baskın hat: spektral", "6", "0,3–1, 1–3, 3–6, 6–10 Hz bant enerjileri, baskın frekans, spektral entropi"],
        ["Baskın hat: zamansal ve RSSI", "9", "Enerji maks./ort./tepe konumu, ilk ve son 1 s oranı, yüksek enerji süresi, "
         "seviye değişimi, taşıyıcı korelasyonu, RSSI std"],
        ["Yardımcı hat", "24", "Aynı 24 özniteliğin ikinci alıcı için hesabı"],
        ["Çapraz hat", "6", "Çift hat etkinliği, hat enerji oranı, birleşik enerji maks., birleşik son 1 s oranı, "
         "hatlar arası PC1 korelasyonu, en büyük RSSI std"],
        ["Toplam", "54", "Yönden bağımsız öznitelik vektörü"],
    ],
    vurgu=lambda s: s[0] == "Toplam",
)

baslik2("Yapay zekâ modelleri ve düşme eşiği")
paragraf(
    "İki farklı yaklaşım karşılaştırılmıştır. (1) Random Forest: 500 karar ağacı, yaprak başına en az 2 örnek ve her "
    "ağacın kendi örneklemine göre dengelenen sınıf ağırlığı (balanced subsample) kullanılmıştır; bu sayede az sayıdaki "
    "düşme örneği her ağaçta eşit söz hakkı alır. (2) 1D-CNN: 102 kanallı (51 baskın + 51 yardımcı) normalize zaman "
    "serisini doğrudan işleyen, yaklaşık 86 bin parametreli hafif bir evrişimli ağdır (Tablo 7). Aşırı öğrenmeyi önlemek "
    "için zaman kaydırma, genlik ölçekleme, Gauss gürültüsü ve %10 rastgele alt taşıyıcı maskeleme ile veri artırma; "
    "AdamW (öğrenme oranı 0,002), kosinüs öğrenme oranı planlaması (45 tur) ve sınıf ağırlıklı çapraz entropi kaybı "
    "kullanılmıştır. Modeller Python ortamında scikit-learn ve PyTorch kütüphaneleriyle geliştirilmiştir."
)
tablo(
    "1D-CNN mimarisi",
    ["Katman", "İşlem", "Çıkış boyutu"],
    [
        ["Girdi", "Çift hatlı normalize CSI (2 kat seyreltilmiş)", "102 × 150"],
        ["Blok 1", "Conv1d(102→64, k=7) + BatchNorm + ReLU + MaxPool(2)", "64 × 75"],
        ["Blok 2", "Conv1d(64→64, k=5) + BatchNorm + ReLU + MaxPool(2)", "64 × 37"],
        ["Blok 3", "Conv1d(64→96, k=3) + BatchNorm + ReLU + MaxPool(2)", "96 × 18"],
        ["Çıkış", "Global ortalama havuzlama + Dropout(0,3) + Linear(96→3)", "3 sınıf olasılığı"],
    ],
)
paragraf(
    "Düşme kararı sabit 0,5 olasılığa göre verilmemiştir. Çapraz doğrulamada yanlış alarm oranını %10’un altında tutan "
    "en yüksek düşme duyarlılığını sağlayan olasılık eşiği seçilmiş ve model dosyasına kaydedilmiştir. Böylece eşik elle "
    "değil, veriden belirlenmiştir."
)

baslik2("Canlı karar motoru")
paragraf(
    "Canlı çalışmada sistem her 0,5 saniyede bir karar üretir ve yalnızca model çıktısına güvenmez. Üç fiziksel gösterge "
    "birlikte kullanılır: 0,5 s pencerede anlık hareket skoru, 4 s pencerede nefes ve küçük kıpırdanmaları izleyen mikro "
    "hareket ve odadaki insan kütlesinin alt taşıyıcı dağılımında yarattığı kalıcı sapmayı ölçen ortam izi (Denklem 4)."
)
denklem("ΔP = (1/51) · Σₖ | X̂ₖ − Tₖ | × 100")
paragraf(
    "Burada Tₖ boş oda kalibrasyonunda öğrenilen taban profilini, X̂ₖ anlık normalize profili gösterir. Düşme adayı "
    "oluştuğunda sistem kişiyi izler: ortam izi ve mikro hareket boş oda düzeyine inerse (< 0,65) kişinin odadan çıktığı "
    "anlaşılarak alarm iptal edilir; kütle odada kalır ve 15 saniye hareket oluşmazsa “kişi kalkamadı” acil durumu "
    "üretilir ve zaman damgalı anlık mesaj bildirimi gönderilir. Yerde hareketsiz yatan kişinin zamanla boş oda olarak "
    "öğrenilmesini önlemek için taban profili son hareketten sonra 180 saniye güncellenmez. Koltukta oturan veya uyuyan "
    "birey için sahte alarm üretmemek amacıyla mikro hareket (≥ 1,10) hareketsizlik sayacını sıfırlar, uzun hareketsizlik "
    "uyarısı yalnızca 30 dakika tam hareketsizlikte verilir ve 23:00–07:00 arasında bu uyarı uyku moduna geçer; ani düşme "
    "tespiti ise her zaman etkindir. İki alıcının bistatik saçılma enerjisi ve dört referans noktadan alınan 102 boyutlu "
    "CSI parmak izi birleştirilerek kişinin oda içindeki yaklaşık konumu yerel üç boyutlu arayüzde gösterilir."
)

baslik2("Doğrulama yöntemi ve metrikler")
paragraf(
    "Aynı 6 saniyelik denemeden çıkan pencerelerin hem eğitimde hem testte bulunması başarımı yapay olarak yükseltir "
    "(veri sızıntısı). Bunu önlemek için deneme bazlı, sınıf oranlarını koruyan 5 katlı çapraz doğrulama "
    "(StratifiedGroupKFold) kullanılmış ve sonuçların rastgele bölmeye bağlı olmadığını göstermek için işlem 5 farklı "
    "bölmeyle tekrarlanmıştır; sonuçlar ortalama ± standart sapma olarak verilmiştir. Düşme örnekleri az olduğundan "
    "yalnız doğruluk yanıltıcıdır; bu nedenle karmaşıklık matrisi, makro F1, düşme duyarlılığı, yanlış alarm oranı, "
    "düşme sınıfı için ROC eğrisi altındaki alan (AUC) ve pencere başına çıkarım süresi raporlanmıştır (Denklem 5–7)."
)
denklem("Doğruluk = (TP + TN) / (TP + TN + FP + FN)")
denklem("Duyarlılık = TP / (TP + FN)     Kesinlik = TP / (TP + FP)     F1 = 2·K·D / (K + D)")
denklem("Yanlış alarm oranı = FP / (FP + TN)")
paragraf(
    "TP doğru yakalanan düşme, FN kaçırılan düşme, FP düşme olmayan pencereye verilen alarm, TN doğru ayrılan düşme "
    "dışı pencere sayısıdır. Ek olarak, daha fazla verinin başarımı ne kadar artıracağını görmek için her katta eğitim "
    "denemelerinin %40, %60, %80 ve %100’ü kullanılarak öğrenme eğrisi çıkarılmıştır. Tüm analizler proje kapsamında "
    "yazılan Python betikleriyle yapılmıştır."
)

# =====================================================================
# İŞ-ZAMAN ÇİZELGESİ (şablondaki tablo yapısı)
# =====================================================================
baslik1("Proje İş-Zaman Çizelgesi")
paragraf("Projenin aylık iş paketleri ve gerçekleşme zamanları Tablo 8’de verilmiştir.")
TABLO_NO[0] += 1
p = _p(WD_ALIGN_PARAGRAPH.LEFT, 6, 3, True)
_font(p.add_run(f"Tablo {TABLO_NO[0]}. "), 11, kalin=True)
_font(p.add_run("Proje iş-zaman çizelgesi"), 11)
aylar = ["NİS", "MAY", "HAZ", "TEM", "AĞU", "EYL", "EKİ", "KAS", "ARA", "OCA"]
isler = [
    ("Literatür taraması ve problem tanımı", [0, 1, 2]),
    ("Donanım temini ve üç kartın yazılımı", [2, 3, 4]),
    ("Sinyal ön işleme ve yerel arayüz", [4, 5]),
    ("Verilerin toplanması ve kalite denetimi", [5, 6, 7]),
    ("Model eğitimi, doğrulama ve analiz", [6, 7, 8]),
    ("Canlı sistem ve bildirim testleri", [7, 8]),
    ("Proje raporu yazımı", [8, 9]),
]
gt = doc.add_table(rows=2 + len(isler), cols=11)
gt.style = "Table Grid"
gt.alignment = WD_TABLE_ALIGNMENT.CENTER
gt.autofit = False
_hucre(gt.cell(0, 0).merge(gt.cell(1, 0)), "İşin Adı", 9, kalin=True, orta=True, dolgu="D9E2F3")
_hucre(gt.cell(0, 1).merge(gt.cell(0, 10)), "AYLAR", 9, kalin=True, orta=True, dolgu="D9E2F3")
for j, ay in enumerate(aylar, start=1):
    _hucre(gt.cell(1, j), ay, 7, kalin=True, orta=True, dolgu="D9E2F3")
for i, (ad, etkin) in enumerate(isler, start=2):
    _hucre(gt.cell(i, 0), ad, 9)
    for j in range(10):
        _hucre(gt.cell(i, j + 1), "X" if j in etkin else "", 9, kalin=True, orta=True,
               dolgu="9DC3E6" if j in etkin else None)
for i, r in enumerate(gt.rows):
    r._tr.get_or_add_trPr().append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
    if i < len(gt.rows) - 1:
        for c in r.cells:
            c.paragraphs[0].paragraph_format.keep_with_next = True
    r.cells[0].width = Cm(5.2)
    for c in r.cells[1:]:
        c.width = Cm(1.08)
_p(sonra=2)

# =====================================================================
# BULGULAR
# =====================================================================
baslik1("Bulgular")
paragraf(
    "Bu bölümde kayıt kalitesi, sinyal ön işleme, etkinliklerin CSI imzaları, model sonuçları, eski kayıt deneyi, "
    "öğrenme eğrisi ve canlı sistem ölçümleri sunulmuştur. Bulgular yorum yapılmadan verilmiş, yorumlar Sonuç ve "
    "Tartışma bölümüne bırakılmıştır."
)

baslik2("Kayıt kalitesi")
_rx2 = OZ["rx2_hz"]
_rx1 = OZ["rx1_hz"]
tablo(
    f"Kayıt kalitesi ölçümleri ({OZ['deneme']} deneme)",
    ["Ölçü", "RX1", "RX2"],
    [
        ["Paket hızı (ort. / en az / en çok)",
         f"{ondalik(_rx1['ort'], 2)} / {ondalik(_rx1['min'], 1)} / {ondalik(_rx1['maks'], 1)} Hz",
         f"{ondalik(_rx2['ort'], 1)} / {ondalik(_rx2['min'], 1)} / {ondalik(_rx2['maks'], 1)} Hz"],
        ["Ortalama kayıp paket", "%0,00", "— (pasif dinleyici)"],
        ["Ortalama RSSI", "−68,4 dBm", "−63,7 dBm"],
        ["Ölü alt taşıyıcı (deneme başına en çok)", "0", "0"],
        ["Denetimden geçemeyen / şüpheli etiketli deneme", "0 / 0", "—"],
    ],
)
paragraf(
    "Tablo 9’da görüldüğü gibi 60 denemenin tamamı kalite denetiminden geçmiş, birebir kopya dosya bulunmamıştır. "
    "RX2’nin 100 Hz’in biraz üzerinde görünmesi, pasif dinleyicinin ayıklanamayan az sayıda yeniden iletim paketini "
    "yakalamasından kaynaklanmaktadır; eğitimde RX2 dizisi RX1 zaman eksenine yeniden örneklendiği için bu durum "
    "sonuçları etkilememektedir. Paket bazlı AGC düzeltmesi uygulandığında boş oda arka plan dalgalanmasının yaklaşık "
    "7 kat azaldığı gözlenmiştir (Şekil 3)."
)
_s_filtre = os.path.join(SONUC, "sekil4_filtre_karsilastirma.png")
if os.path.isfile(_s_filtre):
    sekil(_s_filtre, "Gerçek ESP32 ham CSI genliği ile AGC düzeltmesi ve 10 Hz filtre sonrası sinyalin karşılaştırılması.", 14.5)

baslik2("Etkinliklerin CSI imzaları")
paragraf(
    "Sınıflara göre hareket enerjisi eğrileri Şekil 4’te verilmiştir. Boş odada düşük ve düz bir taban, yürümede kayıt "
    "boyunca yüksek ve dalgalı bir enerji görülmektedir. Düşmede kısa ve keskin bir tepenin ardından enerji boş oda "
    "düzeyine inmektedir. Oturma, yatma ve “diğer” hareketleri de düşmeye benzer tek tepeli eğriler üretmektedir."
)
sekil(os.path.join(SEKIL, "03_hareket_enerjisi_egrileri.png"),
      "Sınıflara göre hareket enerjisi eğrileri (gerçek kayıtlar).", 15.0)
tablo(
    "Sınıflara göre ortalama fiziksel özellikler (60 deneme, 277 pencere)",
    ["Sınıf", "Birleşik tepe enerjisi", "Yardımcı hat tepe enerjisi", "Yüksek enerji süresi (s)", "6–10 Hz bant enerjisi",
     "Son 1 s hareket oranı"],
    [
        ["Boş oda", "0,866", "0,545", "2,951", "0,288*", "0,793"],
        ["Yürüme", "3,392", "2,514", "0,976", "0,079", "0,482"],
        ["Oturma", "2,923", "2,096", "0,825", "0,075", "0,361"],
        ["Yatma", "3,348", "2,101", "0,965", "0,053", "0,409"],
        ["Diğer", "3,727", "2,006", "0,797", "0,060", "0,343"],
        ["Düşme", "3,780", "2,693", "0,660", "0,084", "0,320"],
    ],
    boyut=9,
    vurgu=lambda s: s[0] == "Düşme",
    not_metni="*Boş odada hareket olmadığından normalize 6–10 Hz bandı düz gürültü spektrumunu yansıtır.",
)
paragraf(
    "Tablo 10’a göre düşme sınıfı en yüksek birleşik tepe enerjisine (3,780), en yüksek yardımcı hat enerjisine (2,693), en kısa "
    "yüksek enerji süresine (0,660 s), hareket sınıfları içinde en yüksek 6–10 Hz bant enerjisine (0,084) ve en düşük son "
    "1 saniye hareket oranına (0,320) sahiptir. Varyans analizine (ANOVA) göre üç sınıfı en iyi ayıran öznitelikler baskın "
    "hattın taşıyıcı korelasyonu (F = 2158,1) ve birinci temel bileşenin açıkladığı varyanstır (F = 1609,0). Düşmeyi "
    "normal hareketten ayıran en güçlü öznitelikler ise ikinci alıcıya ait ilk 1 saniye enerji oranı (F = 27,1), baskın "
    "hattın PC1 basıklığı (F = 23,9) ve ikinci alıcının yüksek enerji süresidir (F = 23,1)."
)

baslik2("Sınıf yapısının seçimi")
paragraf(
    "Aynı 277 pencere ve aynı Random Forest modeliyle (en olası sınıf kuralı, 5 katlı deneme bazlı çapraz doğrulama, "
    "5 tekrar) altı alt sınıf ayrı ayrı sınıflandırıldığında doğruluk %53,7 ± 2,0, makro F1 %42,3 ± 2,0 olmuştur. "
    "Hataların çoğu düşmeden değil, oturma, yatma ve “diğer” hareketlerinin birbirine karışmasından kaynaklanmıştır. "
    "Bu hareketler “normal hareket” sınıfında birleştirildiğinde (üç sınıf) doğruluk %87,4 ± 0,6, makro F1 "
    "%67,3 ± 2,1’e yükselmiştir. Bu nedenle sonraki analizlerde üç sınıflı yapı (boş oda, normal hareket, düşme) kullanılmıştır."
)

baslik2("Model sonuçları")
paragraf(
    "Üç sınıflı yapıda, deneme bazlı 5 katlı çapraz doğrulamanın 5 tekrarlı sonuçları Tablo 11’de verilmiştir. "
    "“Önceki düzen” sabit sınıf ağırlıklı (düşme ×10) ve en olası sınıf kuralıyla karar veren Random Forest’ı, "
    "“yeni düzen” ise dengeli Random Forest, veri artırma ve öğrenilen düşme eşiğini göstermektedir."
)
tablo(
    "Random Forest eğitim düzenlerinin karşılaştırılması (5 katlı deneme bazlı çapraz doğrulama, 5 tekrar, ort. ± ss)",
    ["Düzen", "Doğruluk", "Makro F1", "Düşme duyarlılığı", "Yanlış alarm", "Düşme AUC"],
    [
        ["Önceki düzen", ort_ss(ESKI, "dogruluk"), ort_ss(ESKI, "makro_f1"), ort_ss(ESKI, "duyarlilik"),
         ort_ss(ESKI, "yanlis_alarm"), ort_ss(ESKI, "auc", False)],
        ["Yeni düzen", ort_ss(YENI, "dogruluk"), ort_ss(YENI, "makro_f1"), ort_ss(YENI, "duyarlilik"),
         ort_ss(YENI, "yanlis_alarm"), ort_ss(YENI, "auc", False)],
    ],
    boyut=9,
    vurgu=lambda s: s[0] == "Yeni düzen",
    not_metni=f"Yeni düzende seçilen ortalama düşme eşiği {ondalik(YENI['esik'][0], 2)}’dir.",
)
paragraf(
    "Kaydedilen son modellerin (tek bölme, tohum 0) Random Forest ve 1D-CNN karşılaştırması Tablo 12’de, "
    "karmaşıklık matrisleri Şekil 5’te verilmiştir. Boş oda sınıfı her iki modelde de hatasız ayrılmıştır."
)
tablo(
    "Kaydedilen Random Forest ve 1D-CNN modellerinin karşılaştırılması",
    ["Model ve karar kuralı", "Doğruluk", "Makro F1", "Düşme duyarlılığı", "Yanlış alarm", "AUC", "Çıkarım süresi"],
    [
        ["RF (en olası sınıf)", "%88,4", "%70,5", "%12,1", "%1,2", "0,806", "42,64 ms"],
        ["RF (öğrenilen eşik 0,30)", "%85,2", "%76,3", "%42,4", "%9,0", "—", "42,64 ms"],
        ["1D-CNN (en olası sınıf)", "%87,0", "%77,9", "%42,4", "%7,0", "0,829", "0,87 ms"],
        ["1D-CNN (öğrenilen eşik 0,42)", "%85,6", "%77,6", "%48,5", "%9,4", "—", "0,87 ms"],
    ],
    boyut=9,
)
sekil([os.path.join(SEKIL, "egitim_karmasiklik_RF_karisik.png"),
       os.path.join(SEKIL, "egitim_karmasiklik_CNN_karisik.png")],
      "Random Forest (solda) ve 1D-CNN (sağda) modellerinin deneme bazlı çapraz doğrulama karmaşıklık matrisleri.", 15.5)

baslik2("Eski kayıtların etkisi")
tablo(
    "Eski tek alıcılı kayıtların eğitime eklenmesinin etkisi (test yalnız yeni çift alıcılı kayıtlarla)",
    ["Eğitim verisi", "Doğruluk", "Makro F1", "Düşme duyarlılığı", "Yanlış alarm", "Düşme AUC"],
    [
        ["Yalnız yeni veri (60 deneme)", "%85,3", "%76,9", "%45,5", "%9,3", "0,783"],
        ["Yeni + eski veri (78 deneme)", "%84,1", "%73,3", "%32,3", "%8,9", "0,745"],
    ],
    boyut=9,
)
paragraf(
    "Tablo 13’e göre eski 18 kayıt eklendiğinde düşme duyarlılığı %45,5’ten %32,3’e, düşme AUC değeri 0,783’ten "
    "0,745’e düşmüştür. Eski kayıtlarda 38–63 numaralı alt taşıyıcıların genliği yeni kayıtlara göre çok düşüktür "
    "(ortalama mutlak profil farkı 0,366)."
)

baslik2("Öğrenme eğrisi")
_oe = SAY["ogrenme_egrisi"]
_sat = []
for oran, d in sorted(_oe.items(), key=lambda x: float(x[0])):
    _sat.append([f"%{float(oran) * 100:.0f}", ondalik(float(oran) * 8.0, 1),
                 f"{ondalik(d['auc'][0])} ± {ondalik(d['auc'][1])}",
                 f"{yuzde(d['duyarlilik_esikli'][0])} ± {yuzde(d['duyarlilik_esikli'][1]).lstrip('%')}"])
tablo(
    "Eğitim verisi miktarına göre düşme ayrımı (yanlış alarm ≤ %10 koşulunda duyarlılık)",
    ["Kullanılan eğitim denemesi", "Kat başına düşme denemesi", "Düşme AUC", "Düşme duyarlılığı"],
    _sat,
    boyut=10,
)
paragraf(
    "Tablo 14 ve Şekil 6’da görüldüğü gibi eğitimdeki düşme denemesi arttıkça düşme AUC değeri 0,719’dan 0,805’e, "
    "eşikli düşme duyarlılığı %25,3’ten %47,5’e yükselmiştir; eğri henüz doymamıştır (eğim yaklaşık +0,017 AUC / düşme "
    "denemesi)."
)
sekil(os.path.join(SEKIL, "10_ogrenme_egrisi.png"), "Öğrenme eğrisi: eğitimdeki düşme denemesi sayısına göre düşme AUC değeri (solda) ve yanlış alarm ≤ %10 koşulunda düşme duyarlılığı (sağda).", 15.5)

baslik2("Canlı sistem ölçümleri")
paragraf(
    "Canlı karar motoru her 0,5 saniyede bir karar üretmektedir. Pencere başına çıkarım süresi 1D-CNN’de 0,87 ms, "
    "Random Forest’ta 42,64 ms olarak ölçülmüştür; her iki süre de 500 ms’lik karar adımının çok altındadır. Boş odada "
    "66 saniyelik canlı izlemede hiç yanlış hareket alarmı oluşmamış, ortalama hareket skoru eşiğin altında (0,40 < 1,00) "
    "kalmıştır. Konum kestirimi için dört referans noktadan (verici önü, oda ortası, RX1 önü, RX2 önü) 102 boyutlu CSI "
    "parmak izleri kaydedilmiştir."
)

# =====================================================================
# CANLI DÜŞME KARARININ MATEMATİĞİ VE ARAYÜZ
# =====================================================================
baslik2("Canlı düşme kararının matematiksel modeli")
paragraf(
    "Canlı sistemde düşme kararı tek bir sayıya değil, birbirini denetleyen dört katmana dayanır: (i) kalibrasyonla "
    "ölçeklenmiş fiziksel göstergeler, (ii) iki alıcının birleştirilmesi, (iii) yapay zekâ olasılığı ve ardışık onay, "
    "(iv) düşme sonrası durum takibi. Bu bölümde her katmanın, motor.py dosyasında uygulanan matematiksel tanımı "
    "verilmiştir. Tüm hesaplar 100 Hz örnekleme ve 51 aktif alt taşıyıcı üzerinde, her 0,5 saniyede bir yapılır."
)
paragraf(
    "Ön işlenmiş genlik matrisi X (zaman × 51 alt taşıyıcı) önce genel ortalamasına bölünerek X̂ elde edilir. Her alt "
    "taşıyıcının w = 0,5 s (50 örnek) uzunluğundaki kayan penceredeki standart sapması alınır ve 51 taşıyıcı üzerinden "
    "ortalanır (Denklem 8). Hareketsiz bir odada alt taşıyıcılar yalnızca gürültü kadar titrer; hareket eden bir beden "
    "yansıma yollarını değiştirdiği için çok sayıda taşıyıcıda aynı anda büyük salınım oluşur.",
    kalin_on="Anlık hareket ölçüsü: ",
)
denklem("a(t) = 100 · (1/51) · Σₖ √[ (1/w) · Σᵢ X̂ₖ(i)² − μₖ(t)² ] ,   i = t−w+1 … t")
paragraf(
    "Burada μₖ(t) aynı penceredeki ortalamadır. Toplamlar birikimli toplam (cumulative sum) dizileriyle hesaplandığı "
    "için her yeni örnekte işlem maliyeti pencere boyundan bağımsızdır (O(1)); bu, 100 Hz akışta gecikmesiz çalışmayı "
    "sağlar."
)
paragraf(
    "Her oda, mobilya yerleşimi ve kart konumu farklı bir gürültü düzeyi üretir. Bu nedenle sabit eşik kullanılmaz; "
    "boş oda kalibrasyonunda (10 s) ölçülen a₀ dizisinden odaya özgü eşik öğrenilir ve skor bu eşiğe bölünerek "
    "birimsiz hâle getirilir (Denklem 9). Böylece s = 1 her odada “hareket sınırı” anlamına gelir. P₉₉ yüzde 99’luk "
    "dilimi, med ortancayı gösterir; ortanca terimi kalibrasyon sırasında kısa bir kıpırtı olsa bile eşiğin çökmesini "
    "engeller.",
    kalin_on="Odaya uyarlanan eşik: ",
)
denklem("s(t) = a(t) / θₐ ,     θₐ = max( 1,5 · P₉₉(a₀) ,  2,5 · med(a₀) )")
paragraf(
    "Nefes alma ve koltukta kıpırdanma gibi küçük hareketler 0,5 saniyelik pencerede eşiği aşmaz ama 4 saniyelik "
    "ortalamada belirgindir. Mikro hareket skoru m bu uzun ortalamadan, ortam izi skoru p ise Denklem 4’teki profil "
    "farkının 2 saniyelik penceresinden hesaplanır ve kendi kalibrasyon eşikleriyle ölçeklenir (Denklem 10–11). Ortam "
    "izi, kişi tamamen hareketsiz olsa bile bedenin alt taşıyıcı dağılımında bıraktığı kalıcı sapmayı ölçtüğü için "
    "“yerde yatan biri var mı?” sorusunu yanıtlayan temel göstergedir.",
    kalin_on="Mikro hareket ve ortam izi: ",
)
denklem("m(t) = [ (1/Wₘ) · Σ a(t−j) ] / θₘ ,   Wₘ = 4 s ,   θₘ = max( 1,3 · P₉₉(ā₀) ,  1,4 · med(a₀) )")
denklem("p(t) = ΔP(t) / θₚ ,     θₚ = max( 1,6 · P₉₅(ΔP₀) ,  2,2 · med(ΔP₀) ,  1,1 )")
paragraf(
    "İki alıcının skorları ayrı ayrı hesaplanır ve en güçlü kanıt seçilerek birleştirilir (Denklem 12). Kişi bir hattın "
    "Fresnel bölgesinin dışında kalsa bile diğer hat onu görür; RX2 pasif dinleyici olduğu için anlık skoruna 0,9 "
    "ağırlık verilmiştir. Varlık göstergesi v = max(m, p) olarak tanımlanır.",
    kalin_on="Çift alıcı füzyonu: ",
)
denklem("s = max( s₁ , 0,9 · s₂ ) ,    m = max( m₁ , m₂ ) ,    p = max( p₁ , p₂ ) ,    v = max( m , p )")
paragraf(
    "Gösterge eşik çevresinde dalgalandığında durumun sürekli değişmesini önlemek için iki farklı eşik kullanılır: "
    "hareket s > 1,0 olduğunda başlar, s < 0,7 olduğunda biter; varlık v > 1,00 ile başlar, v < 0,75 ile biter ve "
    "4 saniye daha tutulur. Aradaki boşluk (0,7–1,0) gürültünün kararı titretmesini engeller.",
    kalin_on="Histerezis: ",
)
paragraf(
    "Random Forest’ın düşme olasılığı 500 ağacın oylarının ortalamasıdır; 1D-CNN’de ise son katmanın çıktıları softmax "
    "ile olasılığa çevrilir (Denklem 13). Tek bir pencerenin eşiği aşması alarm için yeterli sayılmaz: son üç kararın "
    "(1,5 s) en az ikisinde düşme olasılığı veriden öğrenilen τ eşiğini (Random Forest için τ = 0,30) aşmalı ve odada "
    "kütle bulunmalıdır (Denklem 14). Kütle şartı, odadan koşarak çıkan bir kişinin düşme sanılmasını önler.",
    kalin_on="Yapay zekâ olasılığı ve ardışık onay: ",
)
denklem("P_RF(c | x) = (1/T) · Σₜ Pₜ(c | x) ,  T = 500         P_CNN(c | x) = e^(z_c) / Σⱼ e^(z_j)")
denklem("D(t) = 1  ⇔  Σᵢ₌₀² 𝟙[ P(düşme | xₜ₋ᵢ) ≥ τ ] ≥ 2   ve   ( p ≥ 0,80  veya  m ≥ 0,85 )")
paragraf(
    "Ardışık onayın yanlış alarmı neden azalttığı basit bir olasılık hesabıyla gösterilebilir. Tek bir pencerede yanlış "
    "alarm olasılığı q ise ve kararlar bağımsız kabul edilirse, üç karardan en az ikisinin yanlış olma olasılığı "
    "binom dağılımından Denklem 15 ile bulunur. Çapraz doğrulamada ölçülen q = 0,086 için bu değer yaklaşık 0,021’e "
    "(%2,1) iner; yani pencere düzeyindeki yanlış alarm yaklaşık dört kat azalır. Ardışık pencereler zaman içinde "
    "örtüştüğü için gerçek kararlar tam bağımsız değildir; bu nedenle hesap kesin bir başarım değil, kuralın etkisini "
    "gösteren iyimser bir üst yaklaşım olarak yorumlanmalıdır. Aynı hesap duyarlılık için (r = 0,473) tek üçlüde "
    "yaklaşık 0,46 verir; bir düşme birkaç ardışık üçlü boyunca görüldüğü için olay düzeyinde yakalanma şansı daha "
    "yüksektir.",
    kalin_on="Ardışık onayın olasılıksal etkisi: ",
)
denklem("P(yanlış alarm) = 3q²(1 − q) + q³ = 3q² − 2q³  ≈  3(0,086)² − 2(0,086)³  ≈  0,021")
paragraf(
    "Yapay zekâ modeli yüklenemezse sistem kural tabanlı yedeğe geçer: son 6 saniyenin ilk 4 saniyesinde skor güçlü "
    "hareket eşiğini aşmış (tepe > 4) ve son 2 saniyede skor 1,2’nin altına inmişse, yani “ani güçlü hareket ve "
    "ardından sakinlik” örüntüsü görülmüşse düşme adayı oluşur (Denklem 16).",
    kalin_on="Kural tabanlı yedek: ",
)
denklem("max s(t) > 4 ,  t ∈ [T−6, T−2]     ve     max s(t) < 1,2 ,  t ∈ [T−2, T]")
paragraf(
    "Aday oluştuğu t_d anından itibaren g = t − t_d geçen süre, h = t − t_h son hareketten beri geçen süre olarak "
    "izlenir. Karar kuralları Tablo 15’te, durumlar arası geçişler Şekil 7’de verilmiştir. Yerde yatan kişinin bir süre "
    "sonra boş oda olarak öğrenilmesini önlemek için taban profili yalnızca oda boşken, v < 0,4 iken ve son hareketten "
    "180 s sonra çok yavaş güncellenir (Denklem 17)."
)
tablo(
    "Düşme adayı oluştuktan sonraki karar kuralları (her 0,5 s’de, yukarıdan aşağıya ilk sağlanan kural uygulanır)",
    ["Koşul", "Fiziksel anlamı", "Sonuç"],
    [
        ["s_ham > 2,0 ve g > 1 s", "Kişi yeniden güçlü hareket etti", "Alarm iptal: kalktı"],
        ["g > 2,5 s, p < 0,65 ve m < 0,65", "Ortam izi boş oda düzeyine döndü", "Alarm iptal: odadan çıktı"],
        ["h > 15 s", "Kütle odada, 15 s hiç hareket yok", "KİŞİ KALKAMADI + bildirim"],
        ["g < 12 s veya h > 2 s", "Ani hareket sonrası içeride sakinlik", "DÜŞME ALGILANDI"],
        ["Hiçbiri", "Aday sürdürülemedi", "Normal karara dönülür"],
    ],
    boyut=9.5,
)
denklem("Tₖ ← 0,998 · Tₖ + 0,002 · X̂ₖ    (yalnızca: durum = boş,  v < 0,4,  t − t_h > 180 s)")
sekil(S_DURUM, "Canlı karar motorunun durum makinesi. s: hareket skoru, m: mikro hareket, p: ortam izi, v: varlık, "
      "D(t): yapay zekâ ardışık onayı, g: adaydan beri geçen süre, h: son hareketten beri geçen süre.", 15.5)

baslik2("Karar gecikmesi ve hesaplama yükü")
paragraf(
    "Bir alarm sisteminde doğruluk kadar alarmın ne kadar sürede üretildiği de önemlidir. Karar adımı Δ = 0,5 s "
    "olduğundan ardışık onay kuralı (Denklem 14), ilk eşik aşımına en az bir, en fazla iki karar adımı ekler. Random "
    "Forest çıkarımı pencere başına 42,64 ms sürdüğü için toplam ek gecikme Denklem 18 ile sınırlıdır. Acil durum "
    "bildirimi ise son hareketten 15 saniye sonra üretilir (Denklem 19); bu süre, kendi kendine kalkabilen kişiye fırsat "
    "tanımak ile yardımın gecikmemesi arasındaki denge için seçilmiştir."
)
denklem("Δ_onay + Δ_çıkarım  ≤  2 · 0,5 s + 0,043 s  ≈  1,04 s")
denklem("t_bildirim = t_h + 15 s")
paragraf(
    "Hesaplama yükü de düşüktür: iki alıcıdan saniyede 2 × 100 × 51 = 10 200 genlik değeri gelir. Denklem 8’deki "
    "birikimli toplam yöntemi her yeni örnekte yalnızca sabit sayıda toplama ve çıkarma gerektirir; böylece göstergeler "
    "örnek başına O(51) işlemle güncellenir. Yapay zekâ ise saniyede yalnızca iki kez (her 0,5 s’de) çalışır. Bu "
    "sayede sistem ekran kartı gerektirmeden sıradan bir dizüstü bilgisayarda gerçek zamanlı çalışmaktadır."
)

baslik2("Kullanıcı arayüzü ve örnek alarm akışı")
paragraf(
    "Sistemin çıktısı, tarayıcıda çalışan yerel bir arayüzde gösterilir (internet bağlantısı gerekmez). Arayüzde oda "
    "durumu, üç boyutlu oda modeli üzerinde kişinin yaklaşık konumu, son 20 saniyenin hareket skoru grafiği ve son "
    "10 saniyenin 51 alt taşıyıcıdaki değişimini gösteren ısı haritası birlikte yer alır. Şekil 8 ve Şekil 9’daki "
    "görüntüler, donanım bağlı değilken kullanılan demo modunda (sentetik CSI akışı) alınmıştır; gerçek ölçüm "
    "sonucu olarak değil, karar zincirinin kullanıcıya nasıl yansıdığını göstermek amacıyla verilmiştir."
)
sekil(os.path.join(SEKIL, "arayuz_biri_var.png"),
      "Arayüzde “Odada biri var” durumu: kişi sakin, hareket skoru çoğunlukla eşiğin (kesikli çizgi) altında, ısı "
      "haritasında yalnızca kısa kıpırtılar görülüyor (demo modu).", 14.5)
paragraf(
    "Şekil 9’un sol tarafında hareket skoru grafiğinde güçlü hareket eşiğine (4) ulaşan ani bir tepe ve hemen "
    "ardından eşiğin altına inen sakin bölge görülmektedir; bu, Denklem 14–16’daki “ani hareket + içeride "
    "hareketsizlik” örüntüsüdür. Bu anda göstergeler hareket s = 0,7, mikro hareket m = 0,9 ve ortam izi p = 12,0 "
    "değerindedir. p ≥ 0,80 olduğundan kütle odada kabul edilir, h = 13 s olduğu için durum “Düşme algılandı” olur ve "
    "arayüz kalan süreyi geri sayar. Hareketsizlik 15 saniyeyi aştığında durum “Kişi kalkamadı”ya geçer ve acil "
    "bildirim gönderilir (Şekil 9, sağ)."
)
sekil([os.path.join(SEKIL, "arayuz_dusme.png"), os.path.join(SEKIL, "arayuz_kalkamadi.png")],
      "Düşme sonrası alarm akışı: solda “Düşme algılandı” (13 s hareketsizlik, geri sayım), sağda 15 s eşiği "
      "aşıldıktan sonra “Kişi kalkamadı” acil durumu (demo modu).", 16.0)

# =====================================================================
# SONUÇ VE TARTIŞMA
# =====================================================================
baslik1("Sonuç ve Tartışma")
paragraf(
    "Bu projede kamera, mikrofon veya giyilebilir sensör kullanmadan, toplam maliyeti yaklaşık 910 TL olan üç ESP32 ile "
    "düşme ve düşme sonrası hareketsizlik tespiti yapan yerel bir sistem geliştirilmiş ve gerçek kayıtlarla "
    "değerlendirilmiştir. Hipotezin iki bölümü de desteklenmiştir: boş oda sınıfı hatasız ayrılmış, düşme ise yanlış "
    f"alarm oranı %10’un altında tutulurken {ondalik(YENI['auc'][0])} AUC ile şans düzeyinin (0,5) belirgin biçimde "
    "üzerinde ayırt edilmiştir. Bulgular aşağıda literatürle birlikte yorumlanmıştır."
)
madde("Ucuz donanım doğru ön işlemeyle güvenilir bir sensöre dönüşmektedir. ",
      "Hernandez ve Bulut (2023) uç cihazlarda Wi-Fi algılamanın başlıca engelleri arasında kazanç sıçramalarını ve "
      "ortam parazitini saymıştır. Bu çalışmada sabit modülasyon, kart üzerinde kaynak ve tekrar süzgeçleri, geçersiz "
      "alt taşıyıcıların ayıklanması ve AGC düzeltmesiyle 60 denemenin tamamı %0 kayıpla ve yaklaşık 100 Hz’de "
      "kaydedilmiş, boş oda gürültüsü yaklaşık 7 kat azalmıştır.")
madde("İkinci alıcı ayırt ediciliğe doğrudan katkı yapmaktadır. ",
      "Düşmeyi normal hareketten ayıran en güçlü üç öznitelikten ikisinin ikinci alıcıya ait olması ve düşmede yardımcı "
      "hat enerjisinin “diğer” hareketlere göre belirgin biçimde yükselmesi (2,693’e karşı 2,006), iki hatlı üçgen düzenin "
      "tek hatta görülemeyen bilgiyi yakaladığını göstermektedir.")
madde("Yalnız doğruluğa bakmak yanıltıcıdır. ",
      "Ağırlıksız Random Forest’ın en olası sınıf kuralıyla %88,4 doğruluğa ulaşırken düşmelerin yalnızca %12,1’ini "
      "yakalaması, dengesiz acil durum verisinde doğruluğun tek başına anlamsız olduğunu göstermiştir. Eşiğin çapraz "
      "doğrulamayla veriden öğrenilmesi düşme duyarlılığını, yanlış alarmı %10’un altında tutarak %42–48 düzeyine "
      "çıkarmış; beş tekrarda makro F1 %75,9’dan %77,9’a, AUC 0,782’den 0,805’e yükselirken sonuçların tekrarlar "
      "arası dalgalanması da azalmıştır.")
madde("Literatürle karşılaştırma dikkatle yapılmalıdır. ",
      "Amritha vd. (2026) tek hatlı ESP32 düzeneğiyle %93,1, Chu vd. (2023) dört ortamda %96’nın üzerinde doğruluk "
      "bildirmiştir. Bu projede düşme duyarlılığı daha düşük görünmekle birlikte doğrudan karşılaştırma uygun değildir: "
      "Amritha vd. yalnız yürüme örneklerini negatif sınıf olarak kullanmış ve 29 örnekle çalışmıştır; bu projede ise "
      "düşmeye çok benzeyen oturma, yatma, eğilme ve ani durma bilinçli olarak eklenmiş, değerlendirme pencere değil "
      "deneme düzeyinde ayrılarak en katı biçimde yapılmıştır. Öğrenme eğrisinin henüz doymaması, mevcut sınırın model "
      "kapasitesinden değil, 10 denemelik düşme sınıfının küçüklüğünden kaynaklandığını göstermektedir.")
madde("Hafif model gerçek zamanlı çalışmaktadır. ",
      "1D-CNN, Random Forest’a göre yaklaşık 50 kat daha hızlı (0,87 ms’ye karşı 42,64 ms) ve benzer makro F1 ile "
      "çalışmıştır. Bu hız, modelin ileride bilgisayar olmadan doğrudan bir mikrodenetleyicide çalıştırılabileceğine "
      "işaret etmektedir. Önceki sistemlerin üretimi durmuş pahalı ağ kartlarına dayandığı düşünüldüğünde (Wang vd., "
      "2017; Palipana vd., 2018) önerilen düzenek ekonomik ve sürdürülebilir bir seçenektir.")
madde("Eski kayıtlar bilinçli olarak dışarıda bırakılmalıdır. ",
      "Farklı kart yerleşimiyle alınmış 18 eski kayıt eğitime eklendiğinde düşme AUC değerinin 0,783’ten 0,745’e "
      "düşmesi, daha çok verinin her zaman daha iyi olmadığını; kayıt koşullarının tutarlılığının en az veri miktarı "
      "kadar önemli olduğunu göstermiştir. Bu bulgu, Chen, Zhou ve Lin’in (2023) vurguladığı ortam değişimi sorununun "
      "küçük ölçekli bir örneğidir.")
tablo(
    "Hedeflere ulaşılma durumu",
    ["Hedef", "Hedef değer", "Gerçekleşen", "Durum"],
    [
        ["H1. Güvenilir kayıt", "≥ 90 Hz, kayıp ≤ %2", f"{ondalik(OZ['rx1_hz']['ort'], 1)} Hz, kayıp %0", "Ulaşıldı"],
        ["H2. Varlık tespiti", "≥ %95", "%100 (her iki model)", "Ulaşıldı"],
        ["H3. Düşme ayrımı", "AUC ≥ 0,75", f"{ondalik(YENI['auc'][0])} ± {ondalik(YENI['auc'][1])}", "Ulaşıldı"],
        ["H4. Düşme yakalama", "≥ %80", f"{yuzde(YENI['duyarlilik'][0])} ± {yuzde(YENI['duyarlilik'][1]).lstrip('%')}",
         "Ulaşılamadı"],
        ["H5. Gerçek zamanlılık", "< 500 ms", "1D-CNN 0,87 ms; RF 42,64 ms", "Ulaşıldı"],
        ["H6. Düşük maliyet", "< 1000 TL", "~910 TL", "Ulaşıldı"],
    ],
    boyut=10,
)
paragraf(
    "Tablo 16’da görüldüğü gibi altı hedeften beşine ulaşılmıştır. Düşme duyarlılığı hedefine (H4) ulaşılamamasının "
    "temel nedeni düşme sınıfının yalnızca 10 denemeden oluşmasıdır; öğrenme eğrisi (Tablo 14) düşme denemesi arttıkça "
    "duyarlılığın düzenli olarak yükseldiğini göstermektedir. Bu nedenle sistem bu aşamada tek başına bir alarm cihazı "
    "olarak değil, araştırma prototipi olarak değerlendirilmelidir."
)
paragraf(
    "Sistem kamera ve mikrofon içermediği, görüntü ya da ses kaydetmediği ve tüm işlemleri evdeki bilgisayarda yaptığı "
    "için düşmelerin en sık yaşandığı banyo ve yatak odasında da kullanılabilir. Yaklaşık 910 TL’lik donanımı, "
    "giyilebilir cihazların aksine kullanıcıdan şarj etme ya da takma gibi bir davranış beklememesi ve yalnızca standart "
    "Wi-Fi donanımı kullanması, yaşlanan nüfusta evde yalnız yaşayan bireyler, bakım evleri ve hastane odaları için "
    "yaygınlaştırılabilir bir çözüm olma potansiyeli taşımaktadır. Yazılımın tamamının açık kaynaklı kütüphanelerle "
    "geliştirilmesi ve modelin hafif olması, aynı yöntemin farklı odalara düşük maliyetle uygulanmasını kolaylaştırmaktadır.",
    kalin_on="Potansiyel etki ve yaygınlaştırma: ",
)
paragraf(
    "(i) Kayıtların tamamı tek kişi ve tek odada alındığından modelin yeni kişilere ve yeni odalara "
    "genellemesi henüz ölçülememiştir; sunulan sonuçlar aynı kişi ve odadaki yeni denemelere aittir. (ii) Düşme sınıfı "
    "10 deneme ile küçüktür. (iii) Düşmeler minder üzerinde, sağlıklı bir gönüllü tarafından canlandırılmıştır; yaşlı "
    "bireylerin gerçek düşmeleri farklı olabilir. (iv) Aynı alanda birden fazla kişi veya büyük bir evcil hayvan "
    "bulunması ve kapının kalibrasyondaki konumundan farklı bırakılması ortam izini değiştirebilir; sistem öncelikle yalnız "
    "yaşayan bireyler içindir ve cihaz yeni bir odaya taşındığında boş oda kalibrasyonu yenilenmelidir.",
    kalin_on="Sınırlılıklar: ",
)

# =====================================================================
# ÖNERİLER
# =====================================================================
baslik1("Öneriler")
madde("Veri seti: ",
      "Öğrenme eğrisine göre en büyük kazanç daha fazla düşme kaydından gelecektir. Farklı yönlerde (öne, yana, geriye, "
      "kayarak, yavaşça çökerek) en az 30 düşme ve yanlış alarmı azaltmak için en az 20 ek “diğer” kaydı önerilir. "
      "Olay tepesi kaydın kenarına düşen denemeleri azaltmak için kayıt süresinin 8 saniyeye çıkarılması ve hareketin "
      "başlangıç uyarısından 1–2 saniye sonra yapılması önerilir.")
model_madde = ("Genelleme: ",
               "İkinci bir gönüllü ve ikinci bir oda (veya duvar arkası düzen) ile kayıt alınarak modelin farklı kişi "
               "ve farklı odada başarımı ayrı ayrı ölçülmelidir. Kayıt koşulları (kart yerleşimi, yazılım ayarları) her "
               "kayıtta aynı tutulmalı ve bir kalite denetimiyle belgelenmelidir.")
madde(*model_madde)
madde("Doğrulama: ",
      "Benzer çalışmalarda aynı denemeden çıkan pencereler eğitim ve teste karıştırılmamalı, sonuçlar birden çok "
      "rastgele bölmeyle tekrarlanmalı ve doğruluğun yanında düşme duyarlılığı, yanlış alarm oranı ve AUC verilmelidir.")
madde("Donanım: ",
      "ESP32 ile çalışacakların geçersiz ilk alt taşıyıcıları ve kazanç sıçramalarını mutlaka temizlemesi, kartları metal "
      "yüzeylerden uzak ve antenleri paralel yerleştirmesi önerilir. Harici anten girişli kartlar veya 5 GHz bandı daha "
      "yüksek uzamsal çözünürlük sağlayabilir.")
madde("Uç cihazda çalışma: ",
      "Hafif 1D-CNN modeli 8 bitlik nicemleme ile küçültülerek doğrudan bir mikrodenetleyicide çalıştırılabilir; böylece "
      "bilgisayar gereksinimi kalkar ve sistem prize takıp çalıştırılan bir cihaza dönüşebilir.")
madde("Farklı kullanım alanları: ",
      "Kapı açık ve kapalı durumları için iki ayrı taban profili öğrenilmesi güvenilirliği artırabilir. Ortam izi ve CSI "
      "parmak izi yöntemi, görüş hattı olmadan nesnenin yerinden oynatılmasını da algılayabildiğinden müze vitrinleri ve "
      "arşiv odaları gibi alanlarda temassız bir kurcalanma uyarı sistemine uyarlanabilir.")

# =====================================================================
# KAYNAKLAR (APA 7, alfabetik)
# =====================================================================
baslik1("Kaynaklar")
kaynaklar = [
    "Amritha, S. S., Rahman, A. S., Saleem, M. B., Sankar, V., & Panachakel, J. T. (2026). A proof-of-concept study of "
    "Wi-Fi channel state information-based fall detection using ESP32 devices (arXiv:2611.15532). arXiv. "
    "https://doi.org/10.48550/arXiv.2611.15532",
    "Chen, C., Song, H., Li, Q., Meneghello, F., Restuccia, F., & Cordeiro, C. (2023). Wi-Fi sensing based on IEEE "
    "802.11bf. IEEE Communications Magazine, 61(1), 121–127.",
    "Chen, C., Zhou, G., & Lin, Y. (2023). Cross-domain WiFi sensing with channel state information: A survey. ACM "
    "Computing Surveys, 55(11).",
    "Chu, Y., Cumanan, K., Sankarpandi, S., Smith, S. L., & Dobre, O. A. (2023). Deep learning based fall detection "
    "using WiFi channel state information. IEEE Access, 11, 83763–83780. https://doi.org/10.1109/ACCESS.2023.3300726",
    "Hernandez, S. M., & Bulut, E. (2020). Lightweight and standalone IoT based WiFi sensing for active repositioning "
    "and mobility. In 2020 IEEE 21st International Symposium on a World of Wireless, Mobile and Multimedia Networks "
    "(WoWMoM). IEEE.",
    "Hernandez, S. M., & Bulut, E. (2023). WiFi sensing on the edge: Signal processing techniques and challenges for "
    "real-world systems. IEEE Communications Surveys & Tutorials, 25(1).",
    "Ma, Y., Zhou, G., & Wang, S. (2019). WiFi sensing with channel state information: A survey. ACM Computing "
    "Surveys, 52(3), Article 46.",
    "Palipana, S., Rojas, D., Agrawal, P., & Pesch, D. (2018). FallDeFi: Ubiquitous fall detection using commodity "
    "Wi-Fi devices. Proceedings of the ACM on Interactive, Mobile, Wearable and Ubiquitous Technologies, 1(4), Article 155.",
    "Strohmayer, J., & Kampel, M. (2023). WiFi CSI-based long-range through-wall human activity recognition with the "
    "ESP32. In Computer Vision Systems (ICVS 2023). Springer.",
    "Wang, H., Zhang, D., Wang, Y., Ma, J., Wang, Y., & Li, S. (2017). RT-Fall: A real-time and contactless fall "
    "detection system with commodity WiFi devices. IEEE Transactions on Mobile Computing, 16(2), 511–526.",
    "Wang, W., Liu, A. X., Shahzad, M., Ling, K., & Lu, S. (2015). Understanding and modeling of WiFi signal based "
    "human activity recognition. In Proceedings of the 21st Annual International Conference on Mobile Computing and "
    "Networking (MobiCom ’15) (pp. 65–76). ACM.",
    "Wang, Y., Wu, K., & Ni, L. M. (2017). WiFall: Device-free fall detection by wireless networks. IEEE Transactions "
    "on Mobile Computing, 16(2), 581–594.",
    "Türkiye İstatistik Kurumu. (2025). İstatistiklerle yaşlılar, 2024 [Haber bülteni]. https://data.tuik.gov.tr",
    "World Health Organization. (2021). Falls [Fact sheet]. https://www.who.int/news-room/fact-sheets/detail/falls",
    "Yang, J., Chen, X., Zou, H., Lu, C. X., Wang, D., Sun, S., & Xie, L. (2023). SenseFi: A library and benchmark on "
    "deep-learning-empowered WiFi human sensing. Patterns, 4(3), 100703.",
    "Yousefi, S., Narui, H., Dayal, S., Ermon, S., & Valaee, S. (2017). A survey on behavior recognition using WiFi "
    "channel state information. IEEE Communications Magazine, 55(10), 98–104.",
    "Zhang, D., Wang, H., Wang, Y., & Ma, J. (2015). Anti-Fall: A non-intrusive and real-time fall detector leveraging "
    "CSI from commodity WiFi devices. In Inclusive Smart Cities and e-Health (ICOST 2015). Springer. "
    "https://doi.org/10.1007/978-3-319-19312-0_15",
]
kaynaklar.sort(key=str.casefold)
for k in kaynaklar:
    p = _p(sonra=4)
    p.paragraph_format.left_indent = Cm(1.0)
    p.paragraph_format.first_line_indent = Cm(-1.0)
    _font(p.add_run(k), 11)

doc.core_properties.title = PROJE_ADI
doc.core_properties.author = ""
doc.core_properties.last_modified_by = ""
doc.save(CIKTI)
print(f"Kaydedildi: {CIKTI}")
print(f"Özet: {_kelime} kelime | Proje adı: {len(PROJE_ADI.replace(':', '').split())} kelime | "
      f"Tablo: {TABLO_NO[0]} | Şekil: {SEKIL_NO[0]}")

# Başvuru sistemindeki metin alanları için kopyala-yapıştır dosyası
with open(os.path.join(KOK, "rapor", "tybs_giris_metinleri.txt"), "w", encoding="utf-8") as f:
    f.write("PROJE ADI (sisteme BÜYÜK harflerle, en fazla 15 kelime):\n")
    f.write(PROJE_ADI.replace("i", "İ").replace("ı", "I").upper().replace("Wİ-Fİ", "WI-FI") + "\n\n")
    f.write("ANAHTAR KELİMELER (en fazla 5):\nWi-Fi CSI; düşme tespiti; ESP32; makine öğrenmesi; mahremiyet\n\n")
    f.write(f"PROJE ÖZETİ ({_kelime} kelime, formül içermez):\n{OZET}\n")
