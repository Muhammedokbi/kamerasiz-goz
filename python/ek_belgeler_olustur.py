"""2204-A başvurusundaki "Ek Belgeler" alanı için tek dosya üretir.

Kullanım:  python ek_belgeler_olustur.py
Çıktı   :  <proje kökü>/ek_belgeler.docx  (Word ile PDF'e çevrilir: ek_belgeler.pdf, ad <= 25 karakter)

İçerik (proje raporundaki Ekler tablosuyla aynı numaralar):
  Ek 2. Ayrıntılı veri raporu   (rapor/VERI_RAPORU.md + rapor/sekiller/*.png)
  Ek 3. Kaynak kodları          (kart yazılımları ve temel Python modülleri)
Kişisel bilgi içermez; kapalı test ağının parolası maskelenir.
"""
import os
import re

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

KOK = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAPOR = os.path.join(KOK, "rapor")
CIKTI = os.path.join(KOK, "ek_belgeler.docx")
PROJE_ADI = "Kamerasız Göz: Çift Alıcılı Wi-Fi Kanal Durum Bilgisiyle Mahremiyet Dostu Düşme Tespiti"

KODLAR = [
    ("firmware/tx_verici/tx_verici.ino", "Verici kart (TX)"),
    ("firmware/rx_alici/rx_alici.ino", "Birinci alıcı kart (RX1)"),
    ("firmware/rx2_alici/rx2_alici.ino", "İkinci alıcı kart (RX2, pasif dinleyici)"),
    ("firmware/rx_alici/csi_filtre.h", "Alıcı kartlarda ortak CSI süzgeçleri"),
    ("python/csi_ortak.py", "Veri okuma, ön işleme, pencereleme ve 54 öznitelik"),
    ("python/modeller.py", "Random Forest ve 1D-CNN modelleri"),
    ("python/egit.py", "Deneme bazlı çapraz doğrulama ve model eğitimi"),
    ("python/motor.py", "Canlı karar motoru (ortam izi, hareketsizlik, konum)"),
]

doc = Document()
for sec in doc.sections:
    sec.top_margin = sec.bottom_margin = sec.left_margin = sec.right_margin = Cm(2.0)
st = doc.styles["Normal"]
st.font.name = "Times New Roman"
st.font.size = Pt(11)
st.paragraph_format.space_after = Pt(4)
st.paragraph_format.line_spacing = 1.0


def _font(run, boyut=11, kalin=False, italik=False, ad="Times New Roman"):
    run.font.name = ad
    run.font.size = Pt(boyut)
    run.bold = kalin
    run.italic = italik
    run.font.color.rgb = RGBColor(0, 0, 0)
    rp = run._r.get_or_add_rPr()
    rf = rp.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts")
        rp.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs"):
        rf.set(qn(a), ad)


def satir_ici(p, metin, boyut=11):
    """**kalın**, *italik*, `kod` biçimlerini sade metne çevirir (kalın/italik korunur)."""
    for parca in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*|`[^`]+`)", metin):
        if not parca:
            continue
        if parca.startswith("**"):
            _font(p.add_run(parca[2:-2]), boyut, kalin=True)
        elif parca.startswith("*"):
            _font(p.add_run(parca[1:-1]), boyut, italik=True)
        elif parca.startswith("`"):
            _font(p.add_run(parca[1:-1]), boyut - 1, ad="Consolas")
        else:
            _font(p.add_run(parca), boyut)


def baslik(metin, boyut=13, yeni_sayfa=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.page_break_before = yeni_sayfa
    _font(p.add_run(metin), boyut, kalin=True)


def md_tablo(satirlar):
    hucreler = [[h.strip() for h in s.strip().strip("|").split("|")] for s in satirlar]
    hucreler = [h for h in hucreler if not all(re.fullmatch(r":?-+:?", x) for x in h)]
    t = doc.add_table(rows=len(hucreler), cols=len(hucreler[0]))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, satir in enumerate(hucreler):
        for j, v in enumerate(satir):
            c = t.cell(i, j)
            if i == 0:
                c._tc.get_or_add_tcPr().append(parse_xml(f'<w:shd {nsdecls("w")} w:val="clear" w:fill="D9E2F3"/>'))
            p = c.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            satir_ici(p, v.replace("**", "") if i == 0 else v, 9)
            if i == 0:
                for r in p.runs:
                    r.bold = True
    doc.add_paragraph()


# ---------------- Kapak ----------------
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(120)
_font(p.add_run("EK BELGELER"), 20, kalin=True)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
_font(p.add_run(PROJE_ADI), 14, kalin=True)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(30)
_font(p.add_run("Ek 2. Ayrıntılı veri raporu\nEk 3. Kaynak kodları"), 12)
p = doc.add_paragraph()
p.alignment = WD_ALIGN_PARAGRAPH.CENTER
p.paragraph_format.space_before = Pt(30)
_font(p.add_run("Ek 1 (aydınlatılmış onam formu örneği) proje raporunun içindedir. İmzalı onam formları kişisel "
                "bilgi içerdiğinden yüklenmemiş, istendiğinde sunulmak üzere saklanmaktadır."), 10, italik=True)

# ---------------- Ek 2: veri raporu ----------------
baslik("Ek 2. Ayrıntılı Veri Raporu", 15, yeni_sayfa=True)
with open(os.path.join(RAPOR, "VERI_RAPORU.md"), encoding="utf-8") as f:
    satirlar = f.read().splitlines()
i = 0
tablo_tampon = []
while i < len(satirlar):
    s = satirlar[i]
    if s.startswith("|"):
        tablo_tampon.append(s)
        i += 1
        if i >= len(satirlar) or not satirlar[i].startswith("|"):
            md_tablo(tablo_tampon)
            tablo_tampon = []
        continue
    if s.startswith("# "):
        pass  # ana başlık yerine "Ek 2" başlığı kullanılıyor
    elif s.startswith("## "):
        baslik(s[3:], 12)
    elif s.startswith("!["):
        m = re.match(r"!\[([^\]]*)\]\(([^)]+)\)", s)
        yol = os.path.join(RAPOR, m.group(2))
        if os.path.isfile(yol):
            q = doc.add_paragraph()
            q.alignment = WD_ALIGN_PARAGRAPH.CENTER
            q.add_run().add_picture(yol, width=Cm(14.5))
            c = doc.add_paragraph()
            c.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _font(c.add_run(m.group(1)), 9, italik=True)
    elif re.match(r"^\d+\. ", s) or s.startswith("- "):
        q = doc.add_paragraph()
        q.paragraph_format.left_indent = Cm(0.6)
        q.paragraph_format.first_line_indent = Cm(-0.4)
        satir_ici(q, ("• " + s[2:]) if s.startswith("- ") else s, 10.5)
    elif s.strip() in ("", "---"):
        pass
    else:
        q = doc.add_paragraph()
        q.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        satir_ici(q, s, 10.5)
    i += 1

# ---------------- Ek 3: kaynak kodları ----------------
baslik("Ek 3. Kaynak Kodları", 15, yeni_sayfa=True)
p = doc.add_paragraph()
_font(p.add_run("Aşağıda sistemin temel kaynak kodları verilmiştir. Kapalı test ağının parolası gizlenmiştir. "
                "Arayüz (web) dosyaları, test kodları ve yardımcı betikler yer kazanmak için eklenmemiştir."), 10.5)
for yol, aciklama in KODLAR:
    baslik(f"{yol}  —  {aciklama}", 11)
    with open(os.path.join(KOK, yol), encoding="utf-8") as f:
        kod = f.read()
    kod = re.sub(r'((?:AP|TERMINAL)_SIFRE\s*=\s*")[^"]*(")', r"\1********\2", kod)
    for satir in kod.splitlines():
        q = doc.add_paragraph()
        q.paragraph_format.space_after = Pt(0)
        q.paragraph_format.line_spacing = 1.0
        _font(q.add_run(satir.replace("\t", "    ") or " "), 7, ad="Consolas")

doc.core_properties.author = ""
doc.core_properties.last_modified_by = ""
doc.core_properties.title = "Ek Belgeler"
doc.save(CIKTI)
print("Kaydedildi:", CIKTI)
